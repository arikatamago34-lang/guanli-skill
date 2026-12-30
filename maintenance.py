"""Skill Hub maintenance and standalone bootstrap. Uses only the Python stdlib.

Run backups and restores after the app and its WebView children have exited.
Install and update always stage into a private directory before invoking the
release's installer. Neither operation downloads user data or third-party skills.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import urllib.request
from urllib.error import HTTPError, URLError
import uuid
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile


VERSION = "3.1.1"
REPO = "arikatamago34-lang/guanli-skill"
_RELEASE = f"https://api.github.com/repos/{REPO}/releases/latest"
_VERSION = r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}"
_BACKUP = r"SkillHub-[0-9]{8}-[0-9]{12}-[a-f0-9]{8}\.zip"
_MANIFEST = "skillhub-backup.json"
_BLOCK = 1024 * 1024
_MAX_PACKAGE = 256 * _BLOCK
_MAX_RESTORE = 8 * 1024 * _BLOCK
_MAX_COUNT = 40000
_MAX_MANIFEST = 32 * _BLOCK

# The embedded gallery has a separate WebView profile. Include Chromium's
# LevelDB write-ahead logs, the QuotaManager and IndexedDB blob subdirectories
# as well as the JSON and SQLite stores. No cookies, browser executables,
# cache, test profiles, old backups or machine-specific Local State keys.
_STORES = ("guanli",) + tuple(
    f"{view}/EBWebView/Default/{store}"
    for view in ("view", "view-gallery")
    for store in ("Local Storage", "IndexedDB", "WebStorage")
)


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _plain(path: Path, *, directory: bool) -> bool:
    """Reject reparse points even if a Windows junction's target is missing."""
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    mode_check = stat.S_ISDIR if directory else stat.S_ISREG
    _require(mode_check(st.st_mode) and
             not getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
             f"拒绝链接、重解析点或异常文件类型：{path}")
    return True


def _folder(path: Path, *, create=False) -> bool:
    for part in (*reversed(path.parents), path):
        if not _plain(part, directory=True):
            if not create:
                return False
            part.mkdir()
    return True


def _safe_name(name: str):
    # Use the same rules on every platform, including when testing on Unix.
    for part in name.split("/"):
        _require(part and len(part) <= 255 and not part.endswith((" ", ".")) and
                 not re.search(r'[\x00-\x1f<>:"\\|?*]', part) and
                 not re.fullmatch(r"(?i:con|prn|aux|nul|clock\$|conin\$|conout\$|"
                                  r"(?:com|lpt)[0-9¹²³])", part.partition(".")[0].rstrip()),
                 f"不安全的压缩包路径：{name!r}")


def _members(zf: ZipFile, max_total: int):
    entries = zf.infolist()
    _require(0 < len(entries) <= _MAX_COUNT, "压缩包文件数异常。")
    seen = set()
    total = 0
    for info in entries:
        name = info.filename.removesuffix("/")
        _safe_name(name)
        total += info.file_size
        mode = stat.S_IFMT(info.external_attr >> 16)
        _require(info.orig_filename == info.filename and name.casefold() not in seen and
                 mode in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG) and
                 not info.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT and
                 info.compress_type in (ZIP_STORED, ZIP_DEFLATED) and
                 not info.flag_bits & 1 and total <= max_total and
                 (not info.is_dir() or info.file_size == 0) and
                 info.file_size <= 1500 * max(info.compress_size, 1),
                 f"压缩包包含重复文件、特殊文件或异常大小：{name!r}")
        seen.add(name.casefold())
    return entries


def _copy(source, dest, limit):
    digest = hashlib.sha256()
    total = 0
    while block := source.read(_BLOCK):
        total += len(block)
        _require(total <= limit, "文件超出允许大小。")
        digest.update(block)
        dest.write(block)
    return total, digest.hexdigest()


def _unpack_file(zf, info, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zf.open(info) as source, dest.open("xb") as out:
        size, digest = _copy(source, out, info.file_size)
    _require(size == info.file_size, "解压后的文件大小不符。")
    return digest


def _snapshot(data):
    files = {}
    for store in _STORES:
        base = data / store
        if not _folder(base):
            continue
        # Never follow directory junctions into unrelated folders.
        pending = [base]
        while pending:
            for path in pending.pop().iterdir():
                if stat.S_ISDIR(path.lstat().st_mode):
                    _plain(path, directory=True)
                    pending.append(path)
                else:
                    _plain(path, directory=False)
                    st = path.stat()
                    name = path.relative_to(data).as_posix()
                    _safe_name(name)
                    files[name] = (st.st_size, st.st_mtime_ns, st.st_ino)
    return files


def backups(root: Path) -> list[str]:
    folder = Path(root).absolute() / "backups"
    if not _folder(folder):
        return []
    return sorted((p.name for p in folder.iterdir() if re.fullmatch(_BACKUP, p.name)
                   and _plain(p, directory=False)), reverse=True)


def backup(root: Path) -> Path:
    root = Path(root).absolute()
    data = root / "SkillHub" / "data"
    folder = root / "backups"
    _require(_folder(root), "安装目录不存在。")
    files = _snapshot(data)
    _require(len(files) < _MAX_COUNT and sum(v[0] for v in files.values()) <= _MAX_RESTORE,
             "数据体积或文件数超出内置备份限制，请手动备份整个 data 目录。")
    _folder(folder, create=True)
    name = datetime.now().strftime("SkillHub-%Y%m%d-%H%M%S%f-") + uuid.uuid4().hex[:8] + ".zip"
    target = folder / name
    hashes = {}
    with tempfile.TemporaryDirectory(prefix=".packing-", dir=folder) as temp:
        work = Path(temp) / "snapshot.zip"
        with ZipFile(work, "x", ZIP_DEFLATED, compresslevel=5) as zf:
            for name, (size, _, _) in files.items():
                with (data / name).open("rb") as src, zf.open("data/" + name, "w",
                                                            force_zip64=size >= 2**30) as out:
                    count, hashes[name] = _copy(src, out, size)
                    _require(count == size, "备份期间数据有变化，请关闭程序后重试。")
            manifest = json.dumps({"format": 1, "version": VERSION, "files": hashes},
                                  ensure_ascii=False).encode("utf-8")
            _require(len(manifest) <= _MAX_MANIFEST, "备份清单过大。")
            zf.writestr(_MANIFEST, manifest)
        with ZipFile(work) as zf:
            _members(zf, _MAX_RESTORE + _MAX_MANIFEST)
            _require(zf.testzip() is None, "备份写入校验失败。")
        _require(files == _snapshot(data), "备份期间数据有变化，请关闭程序后重试。")
        work.rename(target)
    return target


def _stage_backup(path, stage):
    with ZipFile(path) as zf:
        entries = _members(zf, _MAX_RESTORE + _MAX_MANIFEST)
        manifest = next((e for e in entries if e.filename == _MANIFEST), None)
        _require(manifest is not None and manifest.file_size <= _MAX_MANIFEST,
                 "缺少有效的 Skill Hub 备份清单。")
        header = json.loads(zf.read(manifest))
        _require(isinstance(header, dict) and header.get("format") == 1 and
                 isinstance(header.get("files"), dict), "备份格式不兼容。")
        hashes = header["files"]
        for info in entries:
            if info is manifest:
                continue
            name = info.filename.removeprefix("data/")
            _require(not info.is_dir() and name != info.filename and name in hashes and
                     any(name.startswith(s + "/") for s in _STORES), "备份包含非应用数据。")
            _require(_unpack_file(zf, info, stage / name) == hashes.pop(name),
                     f"备份校验失败：{name}")
        _require(not hashes, "备份缺少清单中的文件。")


def restore(root: Path, name: str) -> Path:
    """Verify first, take a safety copy, then swap only the app's data stores."""
    root = Path(root).absolute()
    _require(isinstance(name, str) and re.fullmatch(_BACKUP, name) and name in backups(root),
             "请选择本机备份列表中的文件。")
    data = root / "SkillHub" / "data"
    _folder(data.parent, create=True)
    work = Path(tempfile.mkdtemp(prefix=".restore-", dir=data.parent))
    stage = work / "incoming"
    former = work / "previous"
    keep = False
    try:
        _stage_backup(root / "backups" / name, stage)
        safety = backup(root)
        moved = []
        try:
            for store in _STORES:
                current, new, old = data / store, stage / store, former / store
                if _folder(current):
                    old.parent.mkdir(parents=True, exist_ok=True)
                    current.rename(old)
                    moved.append((old, current))
                if new.exists():
                    _folder(current.parent, create=True)
                    new.rename(current)
                    moved.append((current, new))
        except BaseException:
            # Never clean up a former store if a concurrent process locked it.
            keep = True
            for src, dest in reversed(moved):
                src.rename(dest)
            keep = False
            raise
        return safety
    finally:
        if not keep:
            # Only our unique, direct child can be removed here.
            if work.parent == data.parent and work.name.startswith(".restore-"):
                shutil.rmtree(work, ignore_errors=True)


class _GithubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        _require(url.scheme == "https" and url.netloc in {
            "api.github.com", "github.com", "objects.githubusercontent.com",
            "release-assets.githubusercontent.com"}, "GitHub 下载重定向到非预期地址。")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SkillHub/" + VERSION})
    return urllib.request.build_opener(_GithubRedirect()).open(req, timeout=35)


def _tag(metadata):
    _require(isinstance(metadata, dict) and metadata.get("draft") is False and
             metadata.get("prerelease") is False and
             re.fullmatch("v" + _VERSION, metadata.get("tag_name", "")),
             "GitHub 没有可用的稳定版本。")
    return metadata["tag_name"][1:]


def _version(value):
    return tuple(map(int, value.split(".")))


def _public_release():
    # The anonymous REST API has a shared quota. A public release displays the
    # same upload digests in GitHub's own asset list, independent of release notes.
    base = f"https://github.com/{REPO}/releases"
    with _request(base + "/latest") as page:
        url = page.geturl()
    match = re.fullmatch(re.escape(base) + r"/tag/v(" + _VERSION + r")", url)
    _require(match, "无法核对 GitHub 正式发布页。")
    version = match[1]
    tag = "v" + version
    with _request(base + "/expanded_assets/" + tag) as response:
        content = response.read(2 * _BLOCK + 1)
    _require(len(content) <= 2 * _BLOCK, "附件列表过大。")
    html = content.decode("utf8")
    assets = []
    for suffix in (".zip", ".zip.sha256"):
        name = "guanli-skill-" + version + "-windows-x64" + suffix
        address = base + "/download/" + tag + "/" + name
        token = 'href="' + urlsplit(address).path + '"'
        _require(html.count(token) == 1, "找不到唯一的正式发布附件。")
        row = html.split(token, 1)[1].split("</li>", 1)[0]
        values = set(re.findall(r'sha256:[0-9a-f]{64}(?![0-9a-f])', row))
        _require(len(values) == 1, "无法从发布页确认附件 SHA-256。")
        assets.append(dict(name=name, state="uploaded", digest=values.pop(),
                           browser_download_url=address))
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": assets,
            "_public_asset_page": True}


def latest_release() -> dict:
    try:
        with _request(_RELEASE) as response:
            payload = response.read(2 * _BLOCK + 1)
    except HTTPError as exc:
        if exc.code not in (403, 429, 500, 502, 503, 504):
            raise
        return _public_release()
    except (TimeoutError, URLError):
        return _public_release()
    _require(len(payload) <= 2 * _BLOCK, "发布信息超出大小限制。")
    metadata = json.loads(payload)
    _tag(metadata)
    metadata.pop("_public_asset_page", None)
    return metadata


def check_update() -> dict:
    latest = _tag(latest_release())
    available = _version(latest) > _version(VERSION)
    return {"latest": latest, "available": available,
            "message": f"发现新版本 {latest}。" if available else f"当前为 {VERSION}，暂无新版本。"}


def _asset(metadata, name, directory, limit):
    # Construct the URL here, never use an arbitrary URL from an API response.
    url = f"https://github.com/{REPO}/releases/download/{metadata['tag_name']}/{name}"
    matches = [a for a in metadata.get("assets", []) if a.get("name") == name]
    _require(len(matches) == 1, f"官方发布包缺少唯一的 {name} 附件。")
    asset = matches[0]
    expected = asset.get("size")
    public = metadata.get("_public_asset_page") is True and expected is None
    _require(asset.get("state") == "uploaded" and asset.get("browser_download_url") == url and
             (public or (isinstance(expected, int) and 0 < expected <= limit)) and
             re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or ""),
             f"官方附件信息不完整：{name}")
    dest = directory / name
    with _request(url) as src, dest.open("xb") as out:
        size, digest = _copy(src, out, limit if public else expected)
    _require((public or size == expected) and size > 0 and asset["digest"] == "sha256:" + digest,
             f"GitHub 附件校验不符：{name}")
    return dest


def _verify_pair(package):
    checksum = package.with_name(package.name + ".sha256")
    _require(_plain(package, directory=False) and package.stat().st_size <= _MAX_PACKAGE and
             _plain(checksum, directory=False) and checksum.stat().st_size <= 4096,
             "需要完整 ZIP 和同名 .zip.sha256 校验文件。")
    fields = checksum.read_text(encoding="ascii").strip().split()
    with package.open("rb") as src:
        digest = hashlib.file_digest(src, "sha256").hexdigest()
    _require(len(fields) == 2 and fields[1] == package.name and fields[0].lower() == digest,
             "压缩包与 SHA-256 校验文件不符。")


def download_release(metadata: dict, directory: Path) -> Path:
    version = _tag(metadata)
    _require(_version(version) >= _version(VERSION), "拒绝下载较早版本。")
    directory = Path(directory).absolute()
    _folder(directory, create=True)
    name = f"guanli-skill-{version}-windows-x64.zip"
    _asset(metadata, name + ".sha256", directory, 4096)
    package = _asset(metadata, name, directory, _MAX_PACKAGE)
    _verify_pair(package)
    return package


def extract_package(package: Path, directory: Path) -> Path:
    package = Path(package).absolute()
    match = re.fullmatch(rf"guanli-skill-({_VERSION})-windows-x64\.zip", package.name)
    _require(match is not None and _version(match[1]) >= _version(VERSION),
             "请选择本版或更新版本的 Windows x64 完整包。")
    _verify_pair(package)
    directory = Path(directory).absolute()
    _folder(directory, create=True)
    prefix = f"guanli-skill-{match[1]}"
    root = directory / prefix
    with ZipFile(package) as zf:
        entries = _members(zf, 4 * _MAX_PACKAGE)
        root.mkdir()
        for info in entries:
            _require(info.filename.startswith(prefix + "/"), "安装包的根目录与版本不符。")
            if info.is_dir():
                continue
            relative = info.filename[len(prefix) + 1:]
            _require(not relative.lower().startswith(("skillhub/data/", "backups/", ".git/")),
                     "安装包不应包含个人数据。")
            _unpack_file(zf, info, root / relative)
    for filename in ("install.py", "maintenance.py", "SkillHub/SkillHub.exe",
                     "SkillHub/bridge.py", "guanli-skill/SKILL.md", "guanli-skill/scripts/guanli.py"):
        _require((root / filename).is_file(), f"安装包缺少 {filename}。")
    return root


def download_update(temp: Path) -> Path:
    metadata = latest_release()
    _require(_version(_tag(metadata)) > _version(VERSION), "暂无更新版本。")
    return extract_package(download_release(metadata, temp), temp)


def _setup():
    parser = argparse.ArgumentParser(description="安装官方 Windows 版 Skill Hub 和 guanli-skill")
    parser.add_argument("command", choices=("setup",))
    parser.add_argument("--package", type=Path, help="可选的本地完整包，请同时下载同名校验文件。")
    parser.add_argument("--target", type=Path)
    parser.add_argument("--no-launch", action="store_true")
    args = parser.parse_args()
    _require(os.name == "nt" and sys.version_info >= (3, 12), "需要 Windows 和 Python 3.12+。")
    import sqlite3  # noqa: F401
    with tempfile.TemporaryDirectory(prefix="SkillHub-") as folder:
        temp = Path(folder)
        package = args.package or download_release(latest_release(), temp)
        root = extract_package(package, temp)
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(root / "install.py"), "install"]
        if args.target:
            cmd.extend(("--target", str(args.target.absolute())))
        if args.no_launch:
            cmd.append("--no-launch")
        return subprocess.run(cmd, cwd=root).returncode


if __name__ == "__main__":
    try:
        sys.exit(_setup())
    except Exception as error:
        sys.exit(f"安装中止。{error}")

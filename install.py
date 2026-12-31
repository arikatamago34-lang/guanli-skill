"""Windows user-level installer and maintenance commands for Skill Hub."""
from __future__ import annotations

import argparse
import base64
import contextlib
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maintenance as m

MANAGED = HERE.name == "manager" and HERE.parent.name == "SkillHub"
ROOT = HERE.parents[1] if MANAGED else HERE
PRODUCT = "arikatamago34-lang/guanli-skill"
VERSION = m.VERSION
HUB = "SkillHub"
SKILL = "guanli-skill"
DATA = "SkillHub/data"
STATE = "SkillHub/manager/state.json"
BIN = "SkillHub/SkillHub.exe"
PY = [sys.executable, "-I", "-B", "-X", "utf8"]
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Install only runtime files. No checkout, source tree, browser profile or user data.
HUB_FILES = (
    "SkillHub.exe Microsoft.Web.WebView2.Core.dll Microsoft.Web.WebView2.WinForms.dll "
    "WebView2Loader.dll WebView2.LICENSE.txt WebView2.NOTICE.txt "
    "bridge.py discovery.py github_public.py resource_store.py director.py recommend.py scan.py styles.py check_discovery.py verify.js 使用说明.md "
    "art.json curated.json office.json other.json plugins.json science.json special.json tools.json web.json "
    "ui/app.js ui/director.css ui/director.js ui/examples.js ui/families.js ui/index.html "
    "ui/inspector.css ui/inspector.js ui/overview.js ui/studio.css ui/studio.js ui/style.css "
    "ui/setup.js ui/setup.css ui/discovery.js ui/discovery.css"
).split()
SKILL_FILES = "SKILL.md agents/openai.yaml references/article.md references/discovery.md references/director.md references/records.md scripts/guanli.py".split()
TOOLS = ("install.py", "maintenance.py", "v3-files.json")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def directory(path):
    path = Path(path)
    require(path.is_absolute() and len(path.drive) == 2 and path.drive[1] == ":" and
            path != Path(path.anchor) and ".." not in path.parts, f"请指定本地绝对目录。{path}")
    return path


def entry():
    home = directory(os.environ.get("CODEX_HOME") or Path.home()/".codex")
    return home/"skills"/SKILL


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(path):
    if not m._plain(path, directory=False):
        return ""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def metadata(root):
    file = root/STATE
    if not m._folder(file.parent) or not m._plain(file, directory=False):
        return {}
    obj = json.loads(file.read_bytes())
    require(obj["product"] == PRODUCT and isinstance(obj["files"], dict), "安装记录无效。")
    require(m._version(obj["version"]) <= m._version(VERSION), "已有较新版本，请使用最新版安装程序。")
    return obj


def identify(link, target):
    if os.path.lexists(link):
        require(link.is_junction() and link.is_dir(), f"已保留原有同名技能或失效联接。{link}")
        skill = link.resolve(strict=True)
        require(skill.name == SKILL, "已有其他来源的技能，未作更改。")
        pointer = skill/"scripts/hub.path"
        root = (directory(pointer.read_text(encoding="utf-8").strip()).parent
                if pointer.is_file() else skill.parent)
        if target:
            require(directory(target).resolve() == root.resolve(), f"已安装到其他位置。{root}")
        if skill != root/SKILL:
            require(metadata(root).get("split") and Path(metadata(root)["skill"]) == skill,
                    "分开安装的目录未配对，未作更改。")
        return root, skill
    root = directory(target or Path(os.environ["LOCALAPPDATA"])/"Programs"/"SkillHub")
    return root, root/SKILL


def target_file(root, skill, name):
    return skill/name[len(SKILL)+1:] if name.startswith(SKILL+"/") else root/name


def payload(source, root, skill):
    result = {}
    for prefix, names in ((HUB,HUB_FILES), (SKILL,SKILL_FILES), ("SkillHub/manager",TOOLS)):
        for name in names:
            path = (source/name if prefix == "SkillHub/manager" else source/prefix/name)
            require(m._plain(path, directory=False), f"需要完整 Windows 发行包，缺少 {path.name}")
            result[prefix+"/"+name] = path.read_bytes()
    result[SKILL+"/scripts/python.txt"] = sys.executable.encode("utf8")
    result["SkillHub/manager/python.txt"] = sys.executable.encode("utf8")
    if skill != root/SKILL:
        result[SKILL+"/scripts/hub.path"] = str(root/HUB).encode("utf8")
    return result


def atom(path, data):
    m._folder(path.parent, create=True)
    temp = path.with_name(".install-"+uuid.uuid4().hex+".tmp")
    try:
        with temp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


@contextlib.contextmanager
def transaction():
    """Small runtime tree. Save originals in memory and roll back in reverse order."""
    history = []
    def put(path, value):
        old = path.read_bytes() if m._plain(path,directory=False) else None
        if old == value:
            return
        if value is None:
            path.unlink()
        else:
            atom(path, value)
        history.append((path, old))
    try:
        yield put
    except BaseException:
        for path, old in reversed(history):
            if old is None:
                path.unlink(missing_ok=True)
            else:
                atom(path, old)
        raise


def desktop():
    if os.environ.get("SKILLHUB_DESKTOP"):
        return directory(os.environ["SKILLHUB_DESKTOP"])
    buf = ctypes.create_unicode_buffer(32768)
    require(ctypes.windll.shell32.SHGetFolderPathW(None, 16, None, 0, buf) == 0, "找不到当前用户桌面。")
    return directory(buf.value)


def shortcut(root, previous, put):
    # WScript creates the real shortcut in the destination folder before the atomic swap.
    folder = desktop()
    folder.mkdir(parents=True,exist_ok=True)
    for name in ("Skill Hub.lnk", "Skill Hub (Codex).lnk"):
        path = folder/name
        current = fingerprint(path)
        if current and previous.get("shortcut") == str(path) and previous.get("shortcutHash")==current:
            return str(path),current
        if not current:
            break
    else:
        raise RuntimeError("桌面有同名快捷方式，已保留。")
    tmp = folder/("SkillHub-"+uuid.uuid4().hex+".lnk")
    code = r"""
$ErrorActionPreference='Stop'
$sc=(New-Object -ComObject WScript.Shell).CreateShortcut($env:GUANLI_LINK)
$sc.TargetPath=$env:GUANLI_EXE
$sc.WorkingDirectory=[IO.Path]::GetDirectoryName($env:GUANLI_EXE)
$sc.IconLocation=$env:GUANLI_EXE+',0'
$sc.Description='Skill Hub - guanli-skill'
$sc.Save()
$read=(New-Object -ComObject WScript.Shell).CreateShortcut($env:GUANLI_LINK)
if ($read.TargetPath -ne $env:GUANLI_EXE) {throw 'Invalid shortcut'}
"""
    shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        subprocess.run([str(shell),"-NoProfile","-NonInteractive","-Command",code],
                       env=dict(os.environ, GUANLI_LINK=str(tmp),GUANLI_EXE=str(root/BIN)),
                       check=True, timeout=25, creationflags=HIDDEN, cwd=shell.parent)
        put(path,tmp.read_bytes())
        return str(path), fingerprint(path)
    finally:
        tmp.unlink(missing_ok=True)


def verify(root, link, skill):
    require(link.is_junction() and link.samefile(skill) and
            (link/"SKILL.md").samefile(skill/"SKILL.md"), "无法验证 Codex 技能联接。")
    result = subprocess.run(PY + [str(link/"scripts/guanli.py"),"status"],capture_output=True,
                            creationflags=HIDDEN, timeout=120, cwd=root)
    require(result.returncode == 0, result.stderr.decode("utf8", "replace")[:800])
    status = json.loads(result.stdout)
    require(status.get("version") == ".".join(VERSION.split(".")[:2]) and
            (root/HUB).samefile(status["home"]), "管家与桌面端版本或位置不匹配。")
    run=subprocess.run([str(root/BIN),"--smoke"],cwd=root/HUB,timeout=125,creationflags=HIDDEN,
                       env=dict(os.environ,SKILLHUB_PYTHON=sys.executable))
    require(run.returncode==0, "桌面程序自检失败，请检查 WebView2 或另一测试进程。")
    return status["skills"]


def launch(root):
    subprocess.Popen([str(root/BIN)],cwd=root/HUB, close_fds=True,
                     env=dict(os.environ,SKILLHUB_PYTHON=sys.executable),
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def idle(root):
    # An open executable cannot be updated safely, and WebView data needs a clean shutdown.
    exe = root/BIN
    if not exe.is_file():
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle=kernel.CreateFileW(str(exe),0x40000000,0,None,3,0,None)
    if handle == ctypes.c_void_p(-1).value:
        raise RuntimeError("请保存后从托盘退出 Skill Hub，并确认安装目录可写。")
    kernel.CloseHandle(ctypes.c_void_p(handle))


@contextlib.contextmanager
def lock(root):
    import msvcrt
    m._folder(root/HUB/"manager",create=True)
    path=root/HUB/"manager"/"install.lock"
    m._plain(path,directory=False)
    with path.open("a+b") as f:
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:
            idle(root)
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)



def install(source, target=None, *, migrate=None):
    import _winapi
    import sqlite3
    link = entry()
    if migrate is None:
        root, skill = identify(link, target)
    else:
        # A local operator can authorize a previously verified split installation.
        root, skill = directory(target), link.resolve(strict=True)
        require(link.is_junction() and skill.name == SKILL and link.samefile(skill),
                "已有入口不匹配。")
    directory(root)
    directory(skill)
    override = os.environ.get("SKILLHUB_HOME")
    if override:
        require(directory(override).resolve() == (root/HUB).resolve(), "SKILLHUB_HOME 指向另一安装。")
    previous = metadata(root)
    old = previous.get("files",{})
    if previous:
        require(Path(previous["skill"]) == skill and Path(previous["link"]) == link,
                "安装记录和当前用户的入口不一致。")
    elif migrate is not None:
        old = migrate
    elif m._folder(root/HUB) and (root/BIN).is_file():
        # Accept only the published 3.0 release, with exact known hashes.
        old = json.loads((source/"v3-files.json").read_bytes())
        for rel in (BIN, SKILL+"/SKILL.md", SKILL+"/scripts/guanli.py", HUB+"/bridge.py"):
            require(fingerprint(root/rel)==old[rel],"已有安装无法识别，已保留原件。")
    elif os.path.lexists(link):
        raise RuntimeError(f"同名技能已保留。{link}")
    files = payload(source,root,skill)
    require(not root.resolve().is_relative_to(source.resolve()) or previous or old,
            "请为安装选择另一个固定目录，勿覆盖下载目录。")
    changed = []
    for name,data in files.items():
        path=target_file(root,skill,name)
        current=fingerprint(path) if m._folder(path.parent) else ""
        if current == digest(data):
            continue
        require(not current or current==old.get(name),f"保留已有本地修改，请先核对 {path}")
        changed.append((path,data))
    if not previous and not old:
        require(not os.path.lexists(root/BIN), "已有未登记的桌面程序。")
        # A data-only directory after uninstall is fine, an unrelated skill is not.
        require(not (skill/"SKILL.md").exists(), "已有未登记技能，未作更改。")
    new_link = not os.path.lexists(link)
    with lock(root):
        saved = m.backup(root) if old and changed else None
        created = False
        try:
            with transaction() as put:
                for path, data in changed:
                    put(path,data)
                if new_link:
                    link.parent.mkdir(parents=True,exist_ok=True)
                    _winapi.CreateJunction(str(skill),str(link))
                    created=True
                count=verify(root,link,skill)
                shortcut_path, shortcut_hash=shortcut(root,previous,put)
                record=dict(product=PRODUCT,version=VERSION,link=str(link),skill=str(skill),
                            split=skill!=root/SKILL,shortcut=shortcut_path,shortcutHash=shortcut_hash,
                            files={name:digest(data) for name,data in files.items()})
                put(root/STATE,json.dumps(record,ensure_ascii=False,indent=2).encode("utf8"))
        except BaseException:
            if created and link.is_junction() and link.samefile(skill):
                link.rmdir()
            raise
    print(f"Skill Hub {VERSION} 安装完成。管家联接、桌面运行与扫描通过，共 {count} 项。")
    print(f"位置 {root/HUB}\n技能 {link}\n快捷方式 {shortcut_path}")
    if saved:
        print("升级前备份",saved)
    return root


def uninstall(root):
    state=metadata(root)
    require(state,"未找到本安装器的记录。")
    link=entry()
    require(Path(state["link"])==link,"请使用安装时的 Codex 用户目录。")
    skill=directory(state["skill"])
    require(skill.name==SKILL and link.is_junction() and link.samefile(skill),
            "现有技能入口已变化，已取消卸载。")
    allowed={HUB+"/"+x for x in HUB_FILES}|{SKILL+"/"+x for x in SKILL_FILES}
    allowed.update("SkillHub/manager/"+x for x in TOOLS)
    allowed.add("SkillHub/manager/python.txt")
    allowed.update({SKILL+"/scripts/python.txt", SKILL+"/scripts/hub.path"})
    saved=m.backup(root)
    retained=[]
    with transaction() as put:
        for name,expected in state["files"].items():
            require(name in allowed,"安装记录包含未知文件，停止卸载。")
            file=target_file(root,skill,name)
            if m._folder(file.parent) and file.exists():
                if fingerprint(file)==expected:
                    put(file,None)
                else:
                    retained.append(file.name)
        shortcut_file=Path(state["shortcut"])
        if (shortcut_file.parent==desktop() and shortcut_file.name in ("Skill Hub.lnk","Skill Hub (Codex).lnk")
                and fingerprint(shortcut_file)==state["shortcutHash"]):
            put(shortcut_file,None)
        put(root/STATE,None)
        link.rmdir()  # Junction entry only. Never recurse into the skill directory.
    return f"已卸载，数据保留在 {root/HUB/'data'}。备份 {saved}。" + (
        "已修改的文件已保留。"+", ".join(retained) if retained else "")


def wait_app(pid):
    kernel = ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.restype=ctypes.c_void_p
    handle=kernel.OpenProcess(0x100000,False,pid)
    if handle:
        try:
            require(kernel.WaitForSingleObject(ctypes.c_void_p(handle),30000)==0,"应用尚未关闭。")
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    time.sleep(1.4)


def manage(args):
    action=args.action
    if action=="install":
        require(not MANAGED, "请从下载的完整包运行安装。")
        root=install(ROOT,args.target)
        if not args.no_launch:
            launch(root)
        return
    root=ROOT
    if args.parent:
        wait_app(args.parent)
    if action in ("check","list"):
        result=m.check_update() if action=="check" else dict(backups=m.backups(root))
        print(json.dumps(dict(result,type="maintenance",action=action,ok=True),ensure_ascii=False))
        return
    if action=="update":
        require(MANAGED and metadata(root),"请先安装完整版。")
        with tempfile.TemporaryDirectory(prefix="SkillHub-update-") as tmp:
            src=m.download_update(Path(tmp))
            run=subprocess.run(PY+[str(src/"install.py"),"install","--target",str(root),"--no-launch"],
                               cwd=src,creationflags=HIDDEN,capture_output=True,timeout=360)
            require(run.returncode==0,run.stderr.decode("utf8","replace")[-900:])
        return "更新已安装，已保留数据。"
    with lock(root):
        if action=="backup":
            return "备份已保存到 "+str(m.backup(root))
        if action=="restore":
            name=base64.b64decode(args.encoded_name,validate=True).decode() if args.encoded_name else args.name
            return "已恢复。恢复前的备份保存在 "+str(m.restore(root,name))
        if action=="uninstall":
            require(args.ui or args.confirm, "请明确指定 --confirm 卸载。")
            return uninstall(root)


def main():
    parser=argparse.ArgumentParser(description="Skill Hub 4.0 安装与维护")
    parser.add_argument("action",nargs="?",default="install",
                        choices=["install","backup","restore","check","list","update","uninstall"])
    parser.add_argument("--target",type=Path)
    parser.add_argument("--no-launch",action="store_true")
    parser.add_argument("--ui",action="store_true")
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--parent",type=int)
    parser.add_argument("--encoded-name")
    parser.add_argument("--name")
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    ok=False
    try:
        require(os.name=="nt" and sys.version_info>=(3,12) and sys.maxsize>2**32,
                "需要 Windows x64 与 Python 3.12+ x64。")
        message=manage(args)
        ok=True
    except Exception as error:
        message=f"操作中止。{error}"
    if args.ui:
        if (not ok or args.action!="uninstall") and (ROOT/BIN).is_file():
            launch(ROOT)
        if message:
            ctypes.windll.user32.MessageBoxW(None,message,"Skill Hub",0x40 if ok else 0x10)
    elif message:
        print(message,file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__=="__main__":
    sys.exit(main())

"""Offline verification of backups and the updater using disposable data only."""
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maintenance as m


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(prefix="hub-qa-"))
        self.root = Path(tmp).resolve() / "测试安装"
        self.root.mkdir()
        self.data = self.root / "SkillHub/data"
        self.enterContext(patch("urllib.request.OpenerDirector.open",
                                side_effect=AssertionError("Unexpected network request")))

    def write(self, name, data):
        path = self.data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class BackupTests(Sandbox):
    def test_restore_and_undo_include_media_and_director(self):
        samples = ("guanli/hub.json", "guanli/boards/director.sqlite3",
                   "guanli/boards/director.sqlite3-wal",
                   "view/EBWebView/Default/IndexedDB/files.blob/示例",
                   "view/EBWebView/Default/Local Storage/leveldb/000001.log",
                   "view-gallery/EBWebView/Default/WebStorage/QuotaManager")
        files = [self.write(n, b"before") for n in samples]
        others = [self.write(n, b"private") for n in (
            "test-guanli/hub.json", "backups/older.zip",
            "view/EBWebView/Default/Network/Cookies", "personal.txt")]
        saved = m.backup(self.root)
        with ZipFile(saved) as archive:
            self.assertEqual(set(archive.namelist()),
                             {m._MANIFEST, *("data/" + name for name in samples)})
        for p in files:
            p.write_bytes(b"edited")
        extra = self.write("guanli/studio.json", b"extra")
        undo = m.restore(self.root, saved.name)
        self.assertFalse(extra.exists())
        self.assertTrue(all(p.read_bytes() == b"before" for p in files))
        self.assertEqual(set(m.backups(self.root)), {saved.name, undo.name})
        m.restore(self.root, undo.name)
        self.assertEqual(extra.read_bytes(), b"extra")
        self.assertTrue(all(p.read_bytes() == b"edited" for p in files))
        self.assertTrue(all(p.read_bytes() == b"private" for p in others))

    def test_restore_into_empty_install_and_repeat(self):
        self.write("guanli/hub.json", b"payload")
        saved = m.backup(self.root)
        other = self.root / "new"
        other.mkdir()
        (other / "backups").mkdir()
        (other / "backups" / saved.name).write_bytes(saved.read_bytes())
        for _ in range(2):
            m.restore(other, saved.name)
            self.assertEqual((other / "SkillHub/data/guanli/hub.json").read_bytes(), b"payload")
        self.assertEqual(len(m.backups(other)), 3)

    def test_corrupt_content_and_bad_backup_name_keep_current_data(self):
        prefs = self.write("guanli/hub.json", b"saved")
        saved = m.backup(self.root)
        prefs.write_bytes(b"current")
        with ZipFile(saved) as archive:
            manifest = archive.read(m._MANIFEST)
        with ZipFile(saved, "w") as archive:
            archive.writestr(m._MANIFEST, manifest)
            archive.writestr("data/guanli/hub.json", b"wrong")
        for name in (saved.name, "../backups/" + saved.name, "missing.zip"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                m.restore(self.root, name)
            self.assertEqual(prefs.read_bytes(), b"current")
            self.assertEqual(m.backups(self.root), [saved.name])

    def test_reject_out_of_scope_store_even_with_matching_hash(self):
        prefs = self.write("guanli/hub.json", b"saved")
        saved = m.backup(self.root)
        for name in ("guanli/../../bridge.py", "view/EBWebView/Default/Network/Cookies"):
            with ZipFile(saved, "w") as archive:
                archive.writestr(m._MANIFEST, json.dumps({
                    "format": 1, "files": {name: hashlib.sha256(b"bad").hexdigest()}}))
                archive.writestr("data/" + name, b"bad")
            with self.subTest(name=name), self.assertRaises(ValueError):
                m.restore(self.root, saved.name)
            self.assertEqual(prefs.read_bytes(), b"saved")
            self.assertFalse((self.data / name).exists())

    def test_locked_store_rolls_back_previous_swaps(self):
        prefs = self.write("guanli/hub.json", b"saved")
        media = self.write("view/EBWebView/Default/IndexedDB/example", b"saved")
        saved = m.backup(self.root)
        for path in (prefs, media):
            path.write_bytes(b"current")
        rename = Path.rename

        def refuse_media(path, target):
            if path == media.parent:
                self.assertEqual(prefs.read_bytes(), b"saved")
                raise PermissionError("simulated busy file")
            return rename(path, target)

        with patch.object(Path, "rename", refuse_media), self.assertRaises(PermissionError):
            m.restore(self.root, saved.name)
        self.assertEqual(prefs.read_bytes(), b"current")
        self.assertEqual(media.read_bytes(), b"current")
        self.assertEqual(len(m.backups(self.root)), 2)


class ReleaseTests(Sandbox):
    def setUp(self):
        super().setUp()
        self.version = "3.10.0"
        self.enterContext(patch.object(m, "VERSION", "3.1.0"))
        self.name = f"guanli-skill-{self.version}-windows-x64.zip"
        self.resources = {}
        self.enterContext(patch.object(m, "_request", side_effect=self.fetch))

    def fetch(self, url):
        if url == m._RELEASE:
            return io.BytesIO(json.dumps(self.metadata).encode())
        return io.BytesIO(self.resources[url])

    def publish(self, extra=(), wrong_checksum=False):
        stream = io.BytesIO()
        prefix = f"guanli-skill-{self.version}/"
        with ZipFile(stream, "w") as zf:
            for name in ("install.py", "maintenance.py", "SkillHub/SkillHub.exe",
                         "SkillHub/bridge.py", "guanli-skill/SKILL.md",
                         "guanli-skill/scripts/guanli.py"):
                zf.writestr(prefix + name, b"fixture")
            for name in extra:
                if isinstance(name, ZipInfo):
                    name.filename = prefix + name.filename
                else:
                    name = prefix + name
                zf.writestr(name, b"unexpected")
        package = stream.getvalue()
        digest = "0" * 64 if wrong_checksum else hashlib.sha256(package).hexdigest()
        checksum = f"{digest}  {self.name}\n".encode()
        self.metadata = {"tag_name": "v" + self.version, "prerelease": False,
                         "draft": False, "assets": []}
        for name, data in ((self.name, package), (self.name + ".sha256", checksum)):
            url = f"https://github.com/{m.REPO}/releases/download/v{self.version}/{name}"
            self.resources[url] = data
            self.metadata["assets"].append({
                "name": name, "state": "uploaded", "browser_download_url": url,
                "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()})

    def test_download_and_check_newer_stable_version(self):
        self.publish()
        self.assertTrue(m.check_update()["available"])
        extracted = m.download_update(self.root)
        self.assertEqual(extracted.parent, self.root)
        self.assertEqual((extracted / "guanli-skill/SKILL.md").read_bytes(), b"fixture")
        self.assertEqual((extracted / "SkillHub/SkillHub.exe").read_bytes(), b"fixture")

    def test_no_downgrade_or_same_version_update(self):
        self.publish()
        for tag in ("v3.1.0", "v3.0.0"):
            self.metadata["tag_name"] = tag
            self.assertFalse(m.check_update()["available"])
            with self.assertRaises(ValueError):
                m.download_update(self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_reject_draft_unstable_and_wrong_provider(self):
        for key, value in (("draft", True), ("prerelease", True), ("tag_name", "v4-beta")):
            self.publish()
            self.metadata[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.download_update(self.root)
        self.publish()
        self.metadata["assets"][1]["browser_download_url"] = "https://example.invalid/asset"
        with self.assertRaises(ValueError):
            m.download_update(self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_both_github_digests_and_companion_checksum_are_required(self):
        for index in (0, 1, 2):
            self.publish(wrong_checksum=index == 2)
            if index < 2:
                self.metadata["assets"][index]["digest"] = "sha256:" + "0" * 64
            folder = self.root / str(index)
            with self.subTest(index=index), self.assertRaises(ValueError):
                m.download_update(folder)
            self.assertFalse((folder / f"guanli-skill-{self.version}").exists())

    def test_rate_limit_uses_official_asset_page_and_validates_each_digest(self):
        self.publish()
        base = f"https://github.com/{m.REPO}/releases"
        html = "".join('<li><a href="' + a["browser_download_url"].removeprefix("https://github.com")
                       + '">' + a["name"] + '</a><span>' + a["digest"] + '</span></li>'
                       for a in self.metadata["assets"])
        def web(url):
            if url == m._RELEASE:
                raise m.HTTPError(url, 403, "rate limit", {}, None)
            if url == base + "/latest":
                result = io.BytesIO()
                result.geturl = lambda: base + "/tag/v" + self.version
                return result
            if url == base + "/expanded_assets/v" + self.version:
                return io.BytesIO(html.encode())
            return self.fetch(url)
        with patch.object(m, "_request", side_effect=web):
            self.assertTrue(m.download_update(self.root).is_dir())
            html = html.replace(self.metadata["assets"][1]["digest"], "missing")
            with self.assertRaises(ValueError):
                m.latest_release()

    def test_unsafe_archive_entries_rejected(self):
        link = ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for i, entry in enumerate(("../outside", "SkillHub/data/hub.json", "Install.PY",
                                   "NUL.txt", "SkillHub/bridge.py:extra", link)):
            self.publish(extra=[entry])
            folder = self.root / str(i)
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                m.download_update(folder)
            self.assertFalse((folder / "outside").exists())

    def test_same_destination_never_overwrites_files(self):
        self.publish()
        existing = self.root / self.name
        existing.write_bytes(b"previous")
        with self.assertRaises(FileExistsError):
            m.download_update(self.root)
        self.assertEqual(existing.read_bytes(), b"previous")


if __name__ == "__main__":
    unittest.main()

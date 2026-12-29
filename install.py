"""Install the packaged user skill on Windows without modifying shell policy."""
import os
from pathlib import Path
import json
import subprocess
import sys


def install():
    if os.name != "nt" or sys.version_info < (3, 12):
        raise RuntimeError("Requires Windows and Python 3.12+ with SQLite.")
    import sqlite3  # noqa: F401
    root = Path(__file__).resolve().parent
    package = root / "guanli-skill"
    desktop = root / "SkillHub"
    for src in (desktop / "bridge.py", package / "SKILL.md",
                package / "references/director.md", package / "scripts/guanli.py"):
        if not src.is_file():
            raise RuntimeError(f"Extract the entire release before installing. Missing {src}")
    override = os.environ.get("SKILLHUB_HOME", "").strip()
    if override and (not Path(override).is_absolute() or not desktop.samefile(override)):
        raise RuntimeError("SKILLHUB_HOME points to a different folder. No changes made.")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    if not home.is_absolute() or home.drive.startswith("\\"):
        raise RuntimeError("Use an absolute local path for CODEX_HOME.")
    dest = home / "skills" / package.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(dest):
        if not dest.is_dir() or not package.samefile(dest):
            raise RuntimeError(f"Existing installation kept at {dest}. No files replaced.")
        print("This installation is already linked.")
    else:
        # Use the Windows junction primitive also used by CPython's own tests.
        # No shell command is constructed from the user's paths.
        import _winapi
        _winapi.CreateJunction(str(package), str(dest))
    if not package.samefile(dest) or (package / "SKILL.md").read_bytes() != (dest / "SKILL.md").read_bytes():
        raise RuntimeError("Skill entry does not match the selected release.")
    run = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                          str(dest / "scripts/guanli.py"), "status"],
                         capture_output=True, timeout=90, check=True)
    result = json.loads(run.stdout)
    if result.get("version") != "3.0" or not desktop.samefile(result["home"]):
        raise RuntimeError("Unexpected Skill Hub version or location.")
    print(f"Guanli Skill 3.0 verified at {dest}. Open a new chat and type: use guanli-skill")
    if not (desktop / "SkillHub.exe").exists():
        print("Source package detected. See BUILD.md for the desktop app.")


if __name__ == "__main__":
    try:
        install()
    except (ImportError, AttributeError, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Installation stopped. {error}")

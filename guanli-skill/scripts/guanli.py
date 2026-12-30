"""Launch Skill Hub's local bridge from a portable installation or a junction."""
import os
from pathlib import Path
import runpy
import sys


def main():
    if sys.version_info < (3, 12):
        sys.exit("需要 Python 3.12 或更高版本。请使用安装器核验过的解释器。")
    configured = os.environ.get("SKILLHUB_HOME", "").strip()
    pointer = Path(__file__).resolve().with_name("hub.path")
    if not configured and pointer.is_file():
        configured = pointer.read_text(encoding="utf-8-sig").strip()
    if configured:
        hub = Path(configured).expanduser()
        if not hub.is_absolute():
            sys.exit("请将 SKILLHUB_HOME 设为包含 bridge.py 的绝对目录。")
    else:
        # Resolve the junction before ascending to the package root.
        hub = Path(__file__).resolve().parents[2] / "SkillHub"
    engine = hub / "bridge.py"
    if not engine.is_file():
        sys.exit(
            f"没有找到 {engine}。请完整解压发行包，使 guanli-skill 与 SkillHub 并列，"
            "或将 SKILLHUB_HOME 设为包含 bridge.py 的可信绝对目录。"
        )
    sys.dont_write_bytecode = True
    runpy.run_path(str(engine), run_name="__main__")


if __name__ == "__main__":
    main()

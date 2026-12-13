"""Link selected Fab Skills from this checkout into local skill directories."""
import argparse
import os
from pathlib import Path
import shutil
import sys

SKILLS = Path(__file__).resolve().parent / "skills"
HOME = Path.home()
AVAILABLE = ("extract-workflow", "study-design")


def destinations(target):
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude")
    if target in ("both", "claude") or (target == "auto" and (claude.is_dir() or shutil.which("claude") or (HOME / '.local/bin/claude').is_file())):
        yield claude / "skills"
    if target in ("both", "codex") or (target == "auto" and (
            (HOME / ".codex").is_dir() or shutil.which("codex") or
            (HOME / ".local/bin/codex").is_file() or
            Path("/Applications/Codex.app/Contents/Resources/codex").is_file() or
            Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex").is_file())):
        yield HOME / ".agents/skills"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["auto", "claude", "codex", "both"], default="auto")
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument("--skill", choices=(*AVAILABLE, "all"), help="default: extract-workflow")
    choices.add_argument("--study-design", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--dry-run", action="store_true", help="preview links without changes")
    args = parser.parse_args()
    names = AVAILABLE if args.study_design or args.skill == "all" else (args.skill or AVAILABLE[0],)
    links = {folder/name: SKILLS/name for folder in destinations(args.target) for name in names}
    if not links:
        parser.error("Choose --target claude, codex or both.")
    for path, source in links.items():
        if not (source / "SKILL.md").is_file():
            raise ValueError(f"Missing skill in checkout: {source}")
        if path.is_symlink() and path.resolve() == source.resolve():
            continue
        if path.is_symlink() or path.exists():
            raise ValueError(f"Existing installation at {path}. Left untouched.")
    os.umask(0o077)
    for path, source in links.items():
        if args.dry_run:
            print("Keep" if path.is_symlink() else "Link", path, "->", source)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_symlink():
            path.symlink_to(source, target_is_directory=True)
        if not (path / "SKILL.md").samefile(source / "SKILL.md"):
            raise ValueError(f"Link verification failed at {path}")
        print("Linked", path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"Setup stopped: {exc}")

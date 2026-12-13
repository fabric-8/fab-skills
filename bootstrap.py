"""Install the portable workflow skill or opt into the complete Mac profile."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import design

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
SUPPORT = HOME / "Library/Application Support/FabSkills"
WORKFLOW = "extract-workflow"
STUDY = "study-design"


def exists(path):
    return path.exists() or path.is_symlink()


def digest(root):
    if root.is_symlink() or not root.is_dir():
        return None
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            return None
        h.update(str(path.relative_to(root)).encode() + b"\0")
        h.update(b"dir" if path.is_dir() else hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def write_local(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(f.name, path)


def resolve_targets(target):
    if target != "auto":
        return {"claude", "codex"} if target == "both" else {target}
    from discovery import CLAUDE, CODEX
    found = {name for name, tool in (("claude", CLAUDE), ("codex", CODEX))
             if shutil.which(tool) or (HOME / ("." + name)).is_dir()}
    if not found:
        raise ValueError("No provider detected. Choose --target claude, codex or both.")
    return found


def install(targets, full=False, preview=False, study_design=False):
    shared = HOME / ".agents/skills"
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude") / "skills"
    links = []
    for name in ((WORKFLOW, STUDY) if study_design else (WORKFLOW,)):
        skill = ROOT / "skills" / name
        if not (skill / "SKILL.md").is_file():
            raise ValueError(f"Missing portable skill: {name}")
        if "codex" in targets:
            links.append((shared / name, skill))
        if "claude" in targets:
            links.append((claude / name, skill))
    record = SUPPORT / "managed.json"
    previous = json.loads(record.read_text()) if full and record.exists() else {}
    pending = {}
    if full:
        for name in design.names():
            dest = shared / name
            links.append((claude / design.claude_alias(name), dest))
            if design.matches(name, dest):
                continue
            if exists(dest) and (not previous.get(name) or previous[name] != digest(dest)):
                raise ValueError(f"Local override at {dest}. Left untouched.")
            pending[name] = digest(dest)
    for path, target in links:
        if exists(path) and not (path.is_symlink() and path.resolve() == target.resolve()):
            raise ValueError(f"Existing installation at {path}. Left untouched.")
    if preview:
        print("Would stage:", ", ".join(pending) or "nothing")
        for path, target in links:
            print("Keep" if exists(path) else "Link", path, "->", target)
        return
    if full:
        SUPPORT.mkdir(parents=True, exist_ok=True)
        shared.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SUPPORT) as temp:
            for name in pending:
                design.prepare(name, Path(temp) / name)
            for name, expected in pending.items():
                dest = shared / name
                if exists(dest) and (expected is None or digest(dest) != expected):
                    raise ValueError(f"Destination changed: {dest}")
                backup = None
                if exists(dest):
                    backup = SUPPORT / "backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f") / name
                    backup.parent.mkdir(parents=True)
                    dest.rename(backup)
                try:
                    (Path(temp) / name).rename(dest)
                except BaseException:
                    if backup and not exists(dest):
                        backup.rename(dest)
                    raise
        for name in design.names():
            if not design.matches(name, shared / name):
                raise ValueError("Verification failed for " + name)
        write_local(record, {name:digest(shared / name) for name in design.names()})
    for path, target in links:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not exists(path):
            path.symlink_to(target, target_is_directory=True)
        if not (path / "SKILL.md").samefile(target / "SKILL.md"):
            raise ValueError(f"Link verification failed at {path}")
    print("Verified", len(links), "skill links.")


def ensure_every():
    from discovery import CODEX, CLAUDE
    from maintain import EVERY, MARKET, NAME
    def output(*args):
        return subprocess.check_output(args, text=True, timeout=180, cwd=SUPPORT)
    def command(*args):
        subprocess.run(args, check=True, timeout=200, cwd=SUPPORT)
    url = "https://github.com/" + EVERY + ".git"
    plugins=json.loads(output(CLAUDE,"plugin","list","--json"))
    matched=[p for p in plugins if p["id"].split("@")[0]==NAME and p["scope"]=="user"]
    if not matched:
        markets=json.loads(output(CLAUDE,"plugin","marketplace","list","--json"))
        ids=[m["name"] for m in markets if m.get("url","").removesuffix(".git")==url[:-4]
             or m.get("repo")==EVERY]
        if not ids:
            if any(m["name"]==MARKET for m in markets):
                raise ValueError("Claude marketplace name already in use. Check its source.")
            command(CLAUDE,"plugin","marketplace","add",url)
            ids=[MARKET]
        command(CLAUDE,"plugin","install",NAME+"@"+ids[0],"--scope","user")
    elif not all(p.get("enabled") for p in matched):
        raise ValueError("Every is disabled in Claude. Keeping that preference.")
    listing=output(CODEX,"plugin","marketplace","list")
    if not any(line.split()[:1]==[MARKET] for line in listing.splitlines()):
        command(CODEX,"plugin","marketplace","add",url)
    data=json.loads(output(CODEX,"plugin","list","--marketplace",MARKET,"--available","--json"))
    selected=[p for p in data["installed"] if p['name']==NAME]
    if selected and not selected[0].get('enabled'):
        raise ValueError("Every is disabled in Codex. Keeping that preference.")
    if not selected:
        available=[p for p in data["available"] if p["name"]==NAME]
        if not available or available[0].get("marketplaceSource",{}).get("source","").removesuffix(".git") != url[:-4]:
            raise ValueError("Verify the Codex marketplace source before installing Every.")
        command(CODEX,"plugin","add",NAME+"@"+MARKET)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",choices=["auto","claude","codex","both"],default="auto")
    parser.add_argument("--study-design", action="store_true", help="also link Study Design for the selected providers")
    parser.add_argument("--full",action="store_true",help="macOS with both providers: add six pinned skills, native Every and weekly checks")
    parser.add_argument("--follow",action="store_true",help="opt into automatic clean main updates from this trusted clone at login and weekly")
    parser.add_argument("--dry-run",action="store_true",help="preview link targets without changes or network calls")
    args=parser.parse_args()
    os.umask(0o077)
    targets=resolve_targets(args.target)
    if args.follow and not args.full:
        parser.error("--follow requires --full")
    if args.full:
        from discovery import CLAUDE, CODEX
        if sys.platform!="darwin" or targets!={"claude","codex"} or not all(shutil.which(x) for x in (CLAUDE,CODEX)):
            parser.error("--full needs macOS with both Claude Code and Codex installed.")
        if os.environ.get("CLAUDE_CONFIG_DIR") or Path(os.environ.get("CODEX_HOME") or HOME/".codex").resolve()!=(HOME/".codex").resolve():
            parser.error("Use default provider profiles for --full.")
        if args.follow:
            from sync import origin
            print("Trusted source for login and weekly checks:",origin())
    install(targets, args.full, args.dry_run, study_design=args.study_design)
    if args.full and not args.dry_run:
        ensure_every()
        from discovery import verify
        print(verify())
        import schedule
        schedule.register(args.follow)
    elif args.full:
        print("Would check both native Every installs, validate discovery and register weekly maintenance.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        sys.exit(f"Setup stopped: {exc}")

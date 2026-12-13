"""Opt-in fast-forward from the locally trusted main branch. Never publish."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(['git', '-C', ROOT, *args], text=True,
                                   env=dict(os.environ,GIT_TERMINAL_PROMPT='0'),timeout=90).strip()


def origin():
    if Path(git('rev-parse','--show-toplevel')).resolve()!=ROOT:
        raise ValueError('Run from a dedicated checkout')
    value=git('remote','get-url','origin')
    if not re.fullmatch(r'(?:https://github.com/|git@github.com:)[A-Za-z0-9._-]+/[A-Za-z0-9._-]+',value):
        raise ValueError('Follow needs a clean GitHub origin URL without embedded credentials.')
    return value


def update(trusted):
    if origin()!=trusted:
        raise ValueError('Origin changed. Review before resuming.')
    if git('branch','--show-current')!='main' or git('status','--porcelain','--untracked-files=all'):
        raise ValueError('Local changes or another branch. No sync performed.')
    if not git('ls-remote','origin','refs/heads/main'):
        return 'Waiting for first publication'
    git('fetch','--no-tags','origin','refs/heads/main')
    revision=git('rev-parse','FETCH_HEAD')
    if git('rev-parse','HEAD')==revision:
        return 'Current'
    if git('merge-base','HEAD',revision)!=git('rev-parse','HEAD'):
        raise ValueError('Local commits or divergent history. No sync performed.')
    if git('status','--porcelain','--untracked-files=all') or git('branch','--show-current')!='main':
        raise ValueError('Checkout changed during fetch')
    git('merge','--ff-only','--no-overwrite-ignore',revision)
    return 'Updated to '+revision[:12]


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--trusted-origin',required=True)
    opt=args.parse_args()
    failed=False
    try:
        print(update(opt.trusted_origin))
        subprocess.run([sys.executable,'-B','-c','from bootstrap import install; install({"codex","claude"},full=True)'],
                       cwd=ROOT,check=True,timeout=500)
    except Exception as exc:
        failed=True
        print(f'Sync paused: {exc}',file=sys.stderr)
        subprocess.run(['/usr/bin/osascript','-e','display notification "Check launch-errors.log in FabSkills." with title "Skill sync paused"'])
    check=subprocess.run([sys.executable,'-B',ROOT/'maintain.py','--apply','--notify'])
    sys.exit(check.returncode or int(failed))

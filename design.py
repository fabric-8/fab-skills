"""Prepare verified copies of the six pinned upstream design skills."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
from urllib.request import urlopen

LOCK = json.loads(Path(__file__).with_name('design-lock.json').read_text(encoding='utf-8'))
OVERLAY_PATH = 'agents/openai.yaml'
OVERLAY_CONTENT = b'policy:\n  allow_implicit_invocation: false\n'
MAX_FILE_SIZE = 1024 * 1024


def names():
    """Return the six canonical skill names in lockfile order."""
    return tuple(LOCK['skills'])


def claude_alias(name):
    """Return the Claude skill directory name."""
    return LOCK['skills'][name].get('claude_alias', name)


def _files(name):
    skill = LOCK['skills'][name]
    source = LOCK['sources'][skill['source']]
    files = {
        path: (f"{skill['path']}/{path}", digest)
        for path, digest in skill['files'].items()
    }
    files['LICENSE'] = ('LICENSE', source['license_sha256'])
    if skill.get('manual_invocation'):
        files[OVERLAY_PATH] = (None, LOCK['manual_invocation_sha256'])
    return files


def _digest(content):
    return hashlib.sha256(content).hexdigest()


def _relative_path(path):
    return all(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', part)
               for part in path.split('/'))


def _download(url):
    with urlopen(url, timeout=20) as response:
        content = response.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise ValueError(f'Pinned file exceeds the download size limit: {url}')
    return content


def prepare(name, dest):
    """Create a new staging directory containing the verified skill files."""
    skill = LOCK['skills'][name]
    repo = skill['source']
    revision = LOCK['sources'][repo]['revision']
    if (repo.count('/') != 1 or not _relative_path(repo)
            or not re.fullmatch(r'[a-f0-9]{40}', revision)):
        raise ValueError(f'Invalid source pin for {name}')
    base_url = f'https://raw.githubusercontent.com/{repo}/{revision}'
    dest = Path(dest)
    dest.mkdir()
    try:
        verified = {}
        for path, (remote, digest) in _files(name).items():
            if not _relative_path(path) or (remote is not None and not _relative_path(remote)):
                raise ValueError(f'Invalid pinned path for {name}: {path}')
            content = OVERLAY_CONTENT if remote is None else _download(f'{base_url}/{remote}')
            if _digest(content) != digest:
                raise ValueError(f'SHA-256 mismatch for {name}/{path}')
            verified[path] = content
        for path, content in verified.items():
            target = dest / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as handle:
                handle.write(content)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return dest


def matches(name, path):
    """Check that a physical directory has exactly the pinned files and directories."""
    if name not in LOCK['skills']:
        return False
    root = Path(path)
    files = {path: digest for path, (_, digest) in _files(name).items()}
    directories = {parent.as_posix() for path in files for parent in Path(path).parents}
    directories.discard('.')
    try:
        if not stat.S_ISDIR(root.lstat().st_mode):
            return False
        entries = {entry.relative_to(root).as_posix() for entry in root.rglob('*')}
        if entries != files.keys() | directories:
            return False
        if any(not stat.S_ISDIR((root / path).lstat().st_mode) for path in directories):
            return False
        for path, digest in files.items():
            file = root / path
            if not stat.S_ISREG(file.lstat().st_mode):
                return False
            with file.open('rb') as handle:
                content = handle.read(MAX_FILE_SIZE + 1)
            if len(content) > MAX_FILE_SIZE or _digest(content) != digest:
                return False
    except OSError:
        return False
    return True

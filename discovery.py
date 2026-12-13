"""Read native registries via local initialization only. Never submit a model turn."""
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import time

HOME = Path.home()
CODEX = shutil.which('codex') or next((str(path) for path in [Path('/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex'), Path('/Applications/Codex.app/Contents/Resources/codex'), HOME/'.local/bin/codex'] if path.is_file()), 'codex')
CLAUDE = shutil.which('claude') or str(HOME / '.local/bin/claude')
DESIGN = {'prototype','gestures','review-animations','pick-ui-library','macos-design','choreograph'}
MANUAL = {'prototype','review-animations','pick-ui-library'}
NAMES = DESIGN | {'extract-workflow', 'compound-engineering:ce-plan'}


def handshake(cmd, messages, ready):
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, cwd='/private/tmp', bufsize=0) as process:
        try:
            for row in messages:
                process.stdin.write((json.dumps(row)+'\n').encode())
            with selectors.DefaultSelector() as sel:
                sel.register(process.stdout,selectors.EVENT_READ)
                deadline = time.monotonic()+35
                buf = b''
                while time.monotonic() < deadline and sel.select(timeout=15):
                    chunk = os.read(process.stdout.fileno(),65536)
                    if not chunk:
                        break
                    buf += chunk
                    while b'\n' in buf:
                        line,buf = buf.split(b'\n',1)
                        data=json.loads(line)
                        if ready(data):
                            return data
        finally:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
    raise RuntimeError('No discovery response from ' + Path(cmd[0]).name)


def verify():
    codex = handshake([CODEX,'app-server'],[
        dict(id=1,method='initialize',params={'clientInfo':{'name':'skills_verification','version':'1.0'}}),
        dict(method='initialized',params={}),
        dict(id=2,method='skills/list',params={'cwds':['/private/tmp'],'forceReload':True})
    ],lambda x:x.get('id')==2)
    entries = codex['result']['data'][0]['skills']
    enabled = [s['name'] for s in entries if s.get('enabled')]
    claude = handshake([CLAUDE,'-p','--input-format','stream-json','--output-format','stream-json',
                        '--verbose','--strict-mcp-config','--mcp-config','{"mcpServers":{}}',
                        '--no-session-persistence'],[
        {'type':'control_request','request_id':'verify','request':{'subtype':'initialize'}}
    ],lambda x:x.get('type')=='control_response')
    commands = [s['name'] for s in claude['response']['response']['commands']]
    problems=[]
    study = Path(__file__).resolve().parent / "skills/study-design"
    checked = []
    for provider,items,base in [('Claude',commands,'.claude'),('Codex',enabled,'.agents')]:
        names = NAMES
        link = HOME / base / 'skills/study-design'
        if link.is_symlink() and link.resolve() == study:
            names = NAMES | {'study-design'}
            checked.append(provider)
        for name in sorted(names):
            if items.count(name)!=1:
                problems.append(f'{provider} found {items.count(name)} enabled entries for {name}')
    for name in DESIGN | {'extract-workflow'}:
        root=HOME/'.agents/skills'/name
        other=HOME/'.claude/skills'/('macos-native-ui-design' if name=='macos-design' else name)
        if not (root/'SKILL.md').samefile(other/'SKILL.md'):
            problems.append(f'{name} has diverged across providers')
        if name in MANUAL:
            if ('disable-model-invocation: true' not in (root/'SKILL.md').read_text().split('---')[1]
                    or (root/'agents/openai.yaml').read_text().strip() != 'policy:\n  allow_implicit_invocation: false'):
                problems.append('Check manual-only invocation for '+name)
    if problems:
        raise RuntimeError(', '.join(problems))
    result = 'Both provider registries include the seven shared skills and Every ce-plan'
    if checked:
        result += '. Study Design verified for ' + ' and '.join(checked)
    return result


if __name__ == '__main__':
    print(verify())

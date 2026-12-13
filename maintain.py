"""Weekly, user-local skill maintenance. No Etch, account token or model turn required."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.request import Request, urlopen

from discovery import HOME, CLAUDE, CODEX, verify

SUPPORT = HOME/'Library/Application Support/FabSkills'
REPORT = SUPPORT/'latest.json'
EVERY = 'EveryInc/compound-engineering-plugin'
NAME = 'compound-engineering'
MARKET = 'compound-engineering-plugin'
def claude_market():
    registry=HOME/'.claude/plugins/installed_plugins.json'
    if registry.is_file():
        plugins=json.loads(registry.read_text()).get('plugins',{})
        for name in ('compound-engineering-plugin','every-marketplace'):
            if NAME+'@'+name in plugins:
                return name
    return MARKET

CLAUDE_MARKET = claude_market()
TRUSTED = ('emilkowalski/skills','heygen-com/hyperframes','davepoon/buildwithclaude')
ROOTS = [HOME/'.claude/plugins/marketplaces'/MARKET, HOME/'.codex/.tmp/marketplaces'/MARKET]
MANIFESTS = {'.claude-plugin/plugin.json','.codex-plugin/plugin.json','plugin.json','package.json'}
BASELINE = 'b1c12a3758e9b5c183b6b2f51ce3cdbef73dcbe0'


def read_url(url):
    with urlopen(Request(url,headers={'User-Agent':'FabSkills-local-monitor'}),timeout=30) as r:
        content = r.read(16 * 1024 * 1024 + 1)
    if len(content)>16*1024*1024:
        raise ValueError('oversize source')
    return content


def tree(repo, ref='HEAD'):
    data=json.loads(read_url(f'https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1'))
    if data['truncated'] or not re.fullmatch('[a-f0-9]{40}',data['sha']):
        raise ValueError('incomplete source tree')
    return data['sha'],{e['path']:(e['mode'],e['sha']) for e in data['tree']}


def blob(rev,path,entry):
    data=read_url(f'https://raw.githubusercontent.com/{EVERY}/{rev}/{path}')
    if hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=entry[1]:
        raise ValueError('source content differs from tree')
    return data.decode('utf-8')


def run(*args):
    return subprocess.run(args,cwd=SUPPORT,capture_output=True,text=True,timeout=160,check=True).stdout


def versions():
    c=json.loads(run(CLAUDE,'plugin','list','--json'))
    x=json.loads(run(CODEX,'plugin','list','--marketplace',MARKET,'--json'))['installed']
    a=[s['version'] for s in c if s['id']==NAME+'@'+CLAUDE_MARKET and s['enabled'] and s['scope']=='user']
    b=[s['version'] for s in x if s['pluginId']==NAME+'@'+MARKET and s['enabled']]
    if len(a)!=1 or len(b)!=1:
        raise RuntimeError('Check native plugin availability. Disabled plugins will stay disabled.')
    return a[0],b[0]


def classify(old,new):
    # Only ordinary edits to existing documentation and version bumps can pass.
    changes=[]
    for path in sorted(set(old)|set(new)):
        if old.get(path)==new.get(path):
            continue
        if all(d.get(path,('040000',))[0]=='040000' for d in (old,new)):
            continue
        if any(d.get(path,('',))[0]!='100644' for d in (old,new)):
            return 'added, removed or changed-mode file: '+path
        if not (path in MANIFESTS or (path.endswith('.md') and re.fullmatch('[A-Za-z0-9_./-]+',path))):
            return 'review code, dependency or configuration change: '+path
        changes.append(path)
    return changes


def review(old_rev,old,new_rev,new):
    changes=classify(old,new)
    if isinstance(changes,str):
        return changes
    if len(changes)>30:
        return 'large update, inspect release'
    for path in changes:
        a,b=[blob(r,path,t[path]) for r,t in ((old_rev,old),(new_rev,new))]
        if path in MANIFESTS:
            left,right=json.loads(a),json.loads(b)
            for data in (left,right):
                data.pop('version',None)
            if left!=right:
                return 'manifest changed: '+path
        else:
            if path.endswith('/SKILL.md'):
                if not all(s.startswith('---\n') and '\n---\n' in s for s in (a,b)):
                    return 'unknown skill format: '+path
                if a.partition('\n---\n')[0]!=b.partition('\n---\n')[0]:
                    return 'skill metadata changed: '+path
            added=set(b.splitlines())-set(a.splitlines())
            if any(re.search(r'https?://|!\x60|\x60\x60\x60|\$\(|\b(curl|wget|install|permissions?|hooks?|credentials?|tokens?|scripts?|sudo|npx|npm|pip|bash|upload|execute)\b',s,re.I) for s in added):
                return 'review new instructions: '+path
    return ''


def check_every(state,apply):
    observed=versions()
    state['installed']={'Claude':observed[0],'Codex':observed[1]}
    rev,files=tree(EVERY)
    v=json.loads(blob(rev,'.claude-plugin/plugin.json',files['.claude-plugin/plugin.json']))['version']
    state['available']=v
    state['upstream']=rev
    if observed==(v,v):
        return
    if not re.fullmatch(r'\d+\.\d+\.\d+',v) or not all(re.fullmatch(r'\d+\.\d+\.\d+',n) for n in observed):
        state['review']='unrecognized release format'
        return
    if any(tuple(map(int,n.split('.')))>tuple(map(int,v.split('.'))) for n in observed):
        state['review']='local install is ahead of upstream'
        return
    oldrev=state['checked_revision']
    _,old=tree(EVERY,oldrev)
    known=json.loads(blob(oldrev,'.claude-plugin/plugin.json',old['.claude-plugin/plugin.json']))['version']
    if not set(observed)<={known,v}:
        state['review']='installed version changed independently'
        return
    reason=review(oldrev,old,rev,files)
    if reason or not apply:
        state['review']=reason or 'eligible for automatic update'
        return
    for root in ROOTS:
        if run('/usr/bin/git','-C',root,'remote','get-url','origin').strip().removesuffix('.git')!='https://github.com/'+EVERY:
            raise RuntimeError('Every marketplace source changed')
        if run('/usr/bin/git','-C',root,'status','--porcelain').strip():
            raise RuntimeError('Marketplace has local changes')
    if observed[0]!=v:
        run(CLAUDE,'plugin','marketplace','update',CLAUDE_MARKET,'--json')
        if run('/usr/bin/git','-C',ROOTS[0],'rev-parse','HEAD').strip()!=rev:
            raise RuntimeError('Claude snapshot advanced during review')
        run(CLAUDE,'plugin','update',NAME+'@'+CLAUDE_MARKET,'--scope','user','--json')
    if observed[1]!=v:
        run(CODEX,'plugin','marketplace','upgrade',MARKET,'--json')
        if run('/usr/bin/git','-C',ROOTS[1],'rev-parse','HEAD').strip()!=rev:
            raise RuntimeError('Codex snapshot advanced during review')
        run(CODEX,'plugin','add',NAME+'@'+MARKET,'--json')
    if versions()!=(v,v):
        raise RuntimeError('Every update needs verification')
    state.update(checked_revision=rev,installed={'Claude':v,'Codex':v},updated=True)


def check_skills(report):
    import design
    lock=HOME/'.agents/.skill-lock.json'
    entries=json.loads(lock.read_text())['skills'] if lock.exists() else {}
    for repo in TRUSTED:
        try:
            managed=[name for name in design.names() if design.LOCK['skills'][name]['source']==repo]
            if not managed and not any(e.get('source')==repo for e in entries.values()):
                continue
            rev,remote=tree(repo)
            pending=[]
            for name,entry in entries.items():
                if entry.get('source')!=repo or name in managed:
                    continue
                folder=entry['skillPath'].rsplit('/',1)[0]
                if remote.get(folder,(None,None))[1]!=entry.get('skillFolderHash'):
                    pending.append(name)
            if managed and rev!=design.LOCK['sources'][repo]['revision']:
                _,pinned=tree(repo,design.LOCK['sources'][repo]['revision'])
                for name in managed:
                    folder=design.LOCK['skills'][name]['path']
                    if remote.get(folder)!=pinned.get(folder):
                        pending.append(name)
            report['skills'][repo]={'revision':rev,'review':sorted(pending)}
        except Exception as exc:
            report['errors'].append(repo+': '+type(exc).__name__)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='allow reviewed Every updates and persist report')
    parser.add_argument('--notify',action='store_true',help='post a local notice on meaningful changes')
    opts=parser.parse_args()
    os.umask(0o077)
    SUPPORT.mkdir(parents=True,exist_ok=True)
    guard=(SUPPORT/'check.lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    previous=json.loads(REPORT.read_text()) if REPORT.exists() else {}
    every={'checked_revision':previous.get('every',{}).get('checked_revision',BASELINE)}
    report={'at':datetime.datetime.now().astimezone().isoformat(),'every':every,'skills':{},'errors':[]}
    for label,check in [('Every',lambda:check_every(every,opts.apply)),('Skill sources',lambda:check_skills(report)),('Discovery',verify)]:
        try:
            result=check()
            if label=='Discovery':
                report['discovery']=result
        except Exception as exc:
            report['errors'].append(label+': '+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__))
    if opts.apply:
        tmp=REPORT.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,indent=2)+'\n')
        tmp.replace(REPORT)
        count=sum(len(x['review']) for x in report['skills'].values())
        changed=any(report.get(k)!=previous.get(k) for k in ('skills','errors')) or any(
            every.get(k)!=previous.get('every',{}).get(k) for k in ('installed','review','available'))
        if opts.notify and changed and (report['errors'] or every.get('review') or count or every.get('updated')):
            msg=(f"{len(report['errors'])} checks failed. " if report['errors'] else '')
            if every.get('review'):msg+='Every needs review. '
            if every.get('updated'):msg+='Every updated. '
            if count:msg+=f'{count} skill changes available. '
            msg+='See FabSkills/latest.json in Application Support.'
            run('/usr/bin/osascript','-e',f'display notification "{msg}" with title "Skill maintenance"')
    print(json.dumps(report,indent=2))
    return int(bool(report['errors']))


if __name__=='__main__':
    raise SystemExit(main())

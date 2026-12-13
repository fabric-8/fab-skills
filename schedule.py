"""Install the weekly job for the current macOS user, without replacing an existing job."""
import os
from pathlib import Path
import plistlib
import subprocess

home=Path.home()
folder=Path(__file__).resolve().parent
support=home/'Library/Application Support/FabSkills'
label='local.fab.skill-maintenance'
job=home/'Library/LaunchAgents'/(label+'.plist')
definition={
    'Label':label,
    'ProgramArguments':['/usr/bin/python3','-B',str(folder/'maintain.py'),'--apply','--notify'],
    'WorkingDirectory':str(support),
    'EnvironmentVariables':{'HOME':str(home),'PATH':str(home/'.local/bin')+':/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'},
    'StartCalendarInterval':{'Weekday':1,'Hour':9,'Minute':0},
    'ProcessType':'Background',
    'StandardErrorPath':str(support/'launch-errors.log')
}

def register(follow=False):
    desired=dict(definition)
    if follow:
        from sync import origin
        desired['RunAtLoad']=True
        desired['ProgramArguments']=['/usr/bin/python3','-B',str(folder/'sync.py'),'--trusted-origin',origin()]
    support.mkdir(parents=True,exist_ok=True)
    job.parent.mkdir(parents=True,exist_ok=True)
    domain=f'gui/{os.getuid()}'
    active=subprocess.run(['/bin/launchctl','print',domain+'/'+label],capture_output=True).returncode==0
    before=job.read_bytes() if job.exists() else None
    if before:
        previous=plistlib.loads(before)
        if previous==desired and active:
            return
        if previous!=desired and (not follow or previous!=definition):
            raise ValueError('A different job is already registered. Left it intact.')
        if active:
            subprocess.run(['/bin/launchctl','bootout',domain+'/'+label],check=True)
    try:
        with job.open('wb' if before else 'xb') as f:
            plistlib.dump(desired,f)
        subprocess.run(['/usr/bin/plutil','-lint',job],check=True)
        subprocess.run(['/bin/launchctl','bootstrap',domain,job],check=True)
    except BaseException:
        if before:
            job.write_bytes(before)
            if active:
                subprocess.run(['/bin/launchctl','bootstrap',domain,job])
        raise


if __name__=='__main__':
    os.umask(0o077)
    register()

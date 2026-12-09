#!/usr/bin/env python3
"""Install persistent boot units and kernel limits for this local lab."""
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import docker

ROOT = Path(__file__).resolve().parents[1]
user = pwd.getpwuid(os.getuid()).pw_name
state = ROOT/'.state'
client = docker.from_env()
config = json.loads((state/'runtime.json').read_text())
for name in ['localstack-aws',*config['nodes']]:
    client.containers.get(name).update(restart_policy={'Name':'unless-stopped'})
paths = list(dict.fromkeys([str(Path(shutil.which(tool)).parent) for tool in ('node','lstk','kubectl','aws','helm','python3')] + ['/usr/local/bin','/usr/bin','/bin']))
path = ':'.join(paths)
unit = f'''[Unit]
Description=LocalStack causal lab saved deployment
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User={user}
Group={pwd.getpwuid(os.getuid()).pw_gid}
SupplementaryGroups=docker
Environment="HOME={Path.home()}"
Environment="PATH={path}"
WorkingDirectory={ROOT}
ExecStart=/bin/bash {ROOT}/scripts/resume.sh
ExecStop=/bin/bash {ROOT}/scripts/suspend.sh
RemainAfterExit=yes
Restart=on-failure
RestartSec=15
TimeoutStartSec=1200
TimeoutStopSec=300

[Install]
WantedBy=multi-user.target
'''
access = f'''[Unit]
Description=Localhost access to causal lab services

[Service]
Type=simple
Environment="PATH={path}"
WorkingDirectory={ROOT}
ExecStartPre=/bin/bash {ROOT}/scripts/wait-ready.sh
ExecStart=/usr/bin/python3 {ROOT}/scripts/access.py
Restart=always
RestartSec=5
TimeoutStartSec=650
TimeoutStopSec=20
KillMode=control-group

[Install]
WantedBy=default.target
'''
(ROOT/'systemd/causal-lab.service').write_text(unit)
(ROOT/'systemd/causal-lab-access.service').write_text(access)
(ROOT/'systemd/90-causal-lab.conf').write_text('fs.inotify.max_user_instances=8192\nfs.inotify.max_user_watches=1048576\n')
# Copy only these named files and use the host's systemd, never modify unrelated units.
installer = '''import pathlib,shutil,subprocess,sys
root=pathlib.Path('/host')
for source,target in [('causal-lab.service','etc/systemd/system/causal-lab.service'),('90-causal-lab.conf','etc/sysctl.d/90-causal-lab.conf')]:
 destination=root/target
 shutil.copyfile('/project/systemd/'+source,destination)
 destination.chmod(0o644)
for command in [['systemctl','daemon-reload'],['systemctl','enable','docker.service','causal-lab.service'],['loginctl','enable-linger',sys.argv[1]],['sysctl','-p','/etc/sysctl.d/90-causal-lab.conf']]:
 subprocess.run(['chroot','/host',*command],check=True)
'''
subprocess.run(['docker','run','--rm','--privileged','--pid=host','-v','/:/host','-v',str(ROOT)+':/project:ro','python:3.12-alpine','python','-c',installer,user],check=True)
# Replace the previous transient access service with an on-disk unit.
subprocess.run(['systemctl','--user','stop','causal-lab-access.service'],check=False)
access_path = Path.home()/'.config/systemd/user/causal-lab-access.service'
access_path.parent.mkdir(parents=True, exist_ok=True)
access_path.write_text(access)
subprocess.run(['systemctl','--user','daemon-reload'],check=True)
subprocess.run(['systemctl','--user','enable','--now','--no-block','causal-lab-access.service'],check=True)
subprocess.run(['docker','run','--rm','--privileged','--pid=host','-v','/:/host','python:3.12-alpine','chroot','/host','systemctl','start','--no-block','causal-lab.service'],check=True)
print('Installed boot, clean shutdown, access and inotify settings.')

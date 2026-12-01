"""Install official NVIDIA container tooling in the existing project WSL only.

Does not install a display driver or restart WSL/Docker. Activation is a separate
idle-only operation, after the active scientific attempt has finished.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,sys,time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.development/gpb-0.8.4rc7'))
from biopack import process
from biopack.common import write_json,require,sha256

out=ROOT/'artifacts/gpb-capability-execution-20261129/gpu-host-02'
out.mkdir(exist_ok=False)
distro=process.wsl_distribution()
require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Only the verified project runtime may be modified')
script='''set -euo pipefail
command -v curl
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends gnupg2
command -v gpg
test ! -e /etc/apt/sources.list.d/nvidia-container-toolkit.list
test ! -e /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL --retry 2 https://nvidia.github.io/libnvidia-container/gpgkey -o /tmp/biopack-nvidia-key-20261129.asc
gpg --batch --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg /tmp/biopack-nvidia-key-20261129.asc
gpg --show-keys --with-fingerprint /tmp/biopack-nvidia-key-20261129.asc
curl -fsSL --retry 2 https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list -o /tmp/biopack-nvidia-list-20261129
sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' /tmp/biopack-nvidia-list-20261129 > /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt-get update -o Dir::Etc::sourcelist=sources.list.d/nvidia-container-toolkit.list -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends nvidia-container-toolkit=1.20.2-1 nvidia-container-toolkit-base=1.20.2-1 libnvidia-container-tools=1.20.2-1 libnvidia-container1=1.20.2-1
nvidia-ctk --version
docker info --format '{{json .Runtimes}}'
'''
(out/'install.sh').write_text(script,encoding='utf8',newline='\n')
start=time.monotonic()
with (out/'install.log').open('wb') as log:
    r=process.run(['wsl','-d',distro,'-u','root','--','bash','-lc',script],stdout=log,stderr=process.STDOUT,timeout=600)
write_json(out/'installation.json',dict(status='installed_not_activated' if r.returncode==0 else 'failed',returncode=r.returncode,
    distro=distro,elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat(),
    official_instructions='https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html',
    script_sha256=sha256(out/'install.sh'),log_sha256=sha256(out/'install.log'),scientific_analysis='not_run',docker_restarted=False,wsl_restarted=False))
print(r.returncode)

"""Build-time dependency resolution in a disposable Linux container, no analysis."""
import json
from pathlib import Path
import re
import subprocess

out = Path('/stage')
packages = ['r-cran-seuratobject', 'r-bioc-rsamtools', 'r-cran-data.table',
            'r-cran-dplyr', 'r-cran-future', 'r-cran-future.apply', 'r-cran-ggplot2',
            'r-cran-pbapply', 'r-cran-tidyr', 'r-cran-patchwork', 'r-cran-stringi',
            'r-cran-fastmatch', 'r-cran-rcpproll', 'r-cran-scales', 'r-cran-rcppeigen',
            'g++', 'make']
subprocess.run(['apt-get', 'update'], check=True)
plan = subprocess.check_output(['apt-get', '-s', 'install', '--no-install-recommends', *packages], text=True)
(out/'apt-simulation.log').write_text(plan)
pins = [f'{m[0]}={m[1]}' for m in re.findall(r'^Inst (\S+)(?: \[[^\]]+\])? \((\S+)', plan, re.M)]
assert pins
(out/'apt-lock.json').write_text(json.dumps(pins, indent=2))
subprocess.run(['apt-get', 'install', '-y', '--no-install-recommends',
                *[p for p in pins if p.split('=')[0] in ('g++', 'make')]], check=True)
subprocess.run(['python', '-m', 'venv', '/tmp/snap-env'], check=True)
cmd = ['/tmp/snap-env/bin/python', '-m', 'pip', 'install', '--dry-run', '--ignore-installed',
       '--report', str(out/'pip-resolution.json'), 'snapatac2==2.8.0', 'numpy==1.26.4',
       'pandas==2.1.1', 'anndata==0.10.9', 'scipy==1.15.3', 'scikit-learn==1.6.1',
       'kaleido==0.2.1', 'macs3==3.0.3']
subprocess.run(cmd, check=True)
report=json.loads((out/'pip-resolution.json').read_text())
(out/'snap-requirements.txt').write_text(''.join(x['metadata']['name']+'=='+x['metadata']['version']+'\n' for x in report['install']))

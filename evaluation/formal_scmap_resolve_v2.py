"""Resolve scmap dependencies in an isolated disposable container."""
import json,re,subprocess
from pathlib import Path
out=Path('/stage')
packages=['g++','make','gfortran','libblas-dev','liblapack-dev','r-cran-dplyr','r-cran-reshape2','r-cran-proxy','r-cran-googlevis','r-cran-ggplot2','r-cran-e1071','r-cran-randomforest','r-cran-rcpparmadillo']
subprocess.run(['apt-get','update'],check=True)
plan=subprocess.check_output(['apt-get','-s','install','--no-install-recommends',*packages],text=True)
(out/'apt-simulation.log').write_text(plan)
pins=[f'{m[0]}={m[1]}' for m in re.findall(r'^Inst (\S+)(?: \[[^\]]+\])? \((\S+)',plan,re.M)]
assert pins
(out/'apt-lock.json').write_text(json.dumps(pins,indent=2))

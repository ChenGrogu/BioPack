from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import subprocess
import json
import time
from biopack.common import ROOT,write_json,sha256

def main():
    start=time.monotonic(); target=ROOT/'artifacts/core.docker.tar'
    info=json.loads(subprocess.check_output(['docker','image','inspect','biopack/core:0.1.0'],text=True))[0]
    subprocess.run(['docker','save','--output',str(target),info['Id']],check=True,timeout=600)
    write_json(ROOT/'artifacts/archive.json',{'status':'passed','format':'docker-archive','path':target.relative_to(ROOT).as_posix(),'image_id':info['Id'],'sha256':sha256(target),'size_bytes':target.stat().st_size,'elapsed_seconds':time.monotonic()-start,'sif':'not_built'})
if __name__=='__main__': main()

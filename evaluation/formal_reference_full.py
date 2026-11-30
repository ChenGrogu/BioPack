"""Full-scale independent native-method comparison, isolated from adapters."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from atac_compare import compare


def main(attempt):
    study=Path('D:/BioPack/formal-study-20261125');protocol=read_json(study/'calibration-protocol-01.json')
    prior=read_json(study/'calibration-analysis-01/report.json')
    require(prior['status']!='running','E_PROTOCOL','Wait for the declared analysis attempt to finish')
    dest=study/f'calibration-references-{attempt:02d}';dest.mkdir(exist_ok=False);scripts=dest/'code';scripts.mkdir()
    names={'atac_reference_signac.py':'atac_reference_signac.py','atac_reference_signac.R':'atac_reference_signac.R','atac_reference_snap_canonical.py':'atac_reference_snap_canonical.py','airway_paired_reference.py':'airway_paired_reference.py','airway_paired_reference.R':'arena_edger_reference.R'}
    for original,target in names.items():
        p=ROOT/'evaluation'/original
        require(sha256(p)==protocol['files'][str(p)],'E_FROZEN','Reference changed since capacity freeze')
        shutil.copyfile(p,scripts/target)
    write_json(dest/'protocol.json',{'source_protocol_sha256':sha256(study/'calibration-protocol-01.json'),'driver_sha256':sha256(__file__),'source_scripts':{str(p):sha256(p) for p in scripts.iterdir()},'tolerances':protocol['reference_tolerances'],'scope':'independent original entrypoints in same pinned environment; no adapter imported'})
    rows=[]
    with process.runtime_session():
        for actual in prior['runs']:
            out=dest/actual['dataset']/actual['tool'];out.mkdir(parents=True);work=out/'work';work.mkdir()
            row={'dataset':actual['dataset'],'tool':actual['tool'],'output':str(out),'status':'not_run'}
            start=time.monotonic()
            try:
                require(actual['status']=='passed','E_UPSTREAM','Adapter result unavailable; keep denominator')
                for path,expected in protocol['files'].items():require(sha256(path)==expected,'E_FROZEN',path)
                req=Path(actual['request']);request=read_json(req);actual_output=Path(actual['output'])
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','12288m','--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4']
                for src,target,ro in [(req.parent,'/inputs',True),(scripts,'/reference',True),(actual_output,'/actual',True),(out,'/outputs',False),(work,'/work',False)]:
                    cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                if actual['tool']=='signac-lsi':
                    exe='python';args=['/reference/atac_reference_signac.py','/inputs/request.json','/outputs']
                elif actual['tool']=='snapatac2-spectral':
                    exe='/opt/snap-env/bin/python';args=['-I','/reference/atac_reference_snap_canonical.py','/inputs/request.json','/outputs']
                else:
                    exe='python';core=read_json(actual_output/'result.json')['outputs']['core']['path']
                    args=['/reference/airway_paired_reference.py','--method','pydeseq2' if actual['tool']=='pydeseq2-rna-paired' else 'edger','--request','/inputs/request.json','--actual','/actual/'+core,'--output','/outputs']
                cmd+=['--entrypoint',exe,actual['image'],*args];row['command']=cmd
                with (out/'runtime.log').open('w',encoding='utf-8') as log:completed=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=request['execution']['timeout_seconds'])
                row['returncode']=completed.returncode;require(completed.returncode==0,'E_REFERENCE','Original call failed; see log')
                row['comparison']=compare(actual_output,out) if actual['tool'] in ('signac-lsi','snapatac2-spectral') else read_json(out/'comparison.json')
                row.update(status=row['comparison']['status'],reference_sha256=sha256(out/'reference.tsv'))
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
            write_json(dest/'report.json',dict(status='running',runs=rows,planned=len(prior['runs'])))
            print(row['dataset'],row['tool'],row['status'],round(row['elapsed_seconds'],1),flush=True)
    write_json(dest/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,planned=len(prior['runs']),formal_heldout=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);main(p.parse_args().attempt)

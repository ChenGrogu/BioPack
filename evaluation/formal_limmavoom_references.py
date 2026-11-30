"""Freeze then execute two independent full-data limma references."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');out=study/'limmavoom-original-references-01';out.mkdir(exist_ok=False)
    code=out/'code';code.mkdir()
    for n in ['limma_voom_original.py','limma_voom_original.R']:shutil.copyfile(ROOT/'evaluation'/n,code/n)
    image='sha256:bc62e21e0d86539a307676db839ee1750cef55215594f65bd3b458a39897a7a6'
    names=['bottomly_21_mice','mammary_luminal_6'];requests=[study/'bulk-data-05'/n/'request.json' for n in names]
    write_json(out/'protocol.json',dict(image_id=image,reference_files={str(p):sha256(p) for p in code.iterdir()},
        request_sha256={str(p):sha256(p) for p in requests},source_report_sha256=sha256(study/'heldout-source-review-01/limma/resolved/sources.json'),
        generated_adapter_exists=False,reference_visible_to_agent=False,rtol=1e-6,atol=1e-8,columns={'effect':'logFC','statistic':'t','pvalue':'P.Value','padj':'adj.P.Val'},
        procedure='Full input counts, TMM, voom span 0.5 with no further between-array normalization, additive categorical design, native moderated t, eBayes trend/robust FALSE, BH over all input genes; no extra filtering'))
    rows=[]
    with process.runtime_session():
        for name,request in zip(names,requests):
            dest=out/name;dest.mkdir();start=time.monotonic();row=dict(dataset=name,status='not_run',output=str(dest))
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','2','--memory','2048m','--tmpfs','/tmp:rw,size=128m','-e','HOME=/tmp','-e','OPENBLAS_NUM_THREADS=2']
            for src,target,ro in [(request.parent,'/inputs',True),(code,'/reference',True),(dest,'/outputs',False)]:cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
            cmd+=['--entrypoint','python',image,'/reference/limma_voom_original.py','/inputs/request.json','/outputs'];row['command']=cmd
            try:
                with (dest/'runtime.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=1800)
                row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Original method failed')
                receipt=read_json(dest/'receipt.json');require(receipt['status']=='passed','E_REFERENCE','Reference incomplete')
                row.update(status='passed',reference_sha256=sha256(dest/'reference.tsv'),receipt=receipt)
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(out/'report.json',dict(status='running',runs=rows));print(name,row['status'],flush=True)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,generated_adapter='not_run',formal_onboarding='not_started'))


if __name__=='__main__':main()

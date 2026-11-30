"""Six full-data Docker checks of unchanged standalone delivery launchers.

Run only after the recorded scientific/automatic queues have terminated. No
direct SingularityCE executable exists on this host; its separate helper
evidence must not be relabelled as a standalone target-host check.
"""
from pathlib import Path
import importlib
import json
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.validation import validate_inputs,validate_output
from evaluation.experiment_judge import native_bulk
from evaluation.formal_serial_recovery_v3 import idle

STUDY=Path('D:/BioPack/formal-study-20261125');SSD=ROOT/'artifacts/formal-recovery-20261126'


def stop_owned(temporary):
    # This is called only after the outer launch process times out. Restrict
    # cleanup by the exact temporary mount tree; unrelated jobs are untouched.
    ids=process.check_output(['docker','ps','-q'],text=True,timeout=30).split();stopped=[]
    if not ids:return stopped
    root=process.linux_path(str(temporary)).replace('\\','/').rstrip('/')+'/'
    for info in json.loads(process.check_output(['docker','inspect',*ids],text=True,timeout=30)):
        if any(m.get('Source','').replace('\\','/').startswith(root) for m in info.get('Mounts',[])):
            result=process.run(['docker','stop','--time','5',info['Id']],capture_output=True,text=True,timeout=20)
            stopped.append(dict(container_id=info['Id'],returncode=result.returncode))
    return stopped


def main():
    out=SSD/'portable-launcher-checks-02';out.mkdir(exist_ok=False)
    mapping=[
        ('annotation-selection-02','annotation-references-02',{'scmap-reference':'scmap_compare','singler-reference':'singler_compare'}),
        ('bulk-selection-01','bulk-references-01',{}),
        ('atac-binary-selection-01','atac-binary-references-01',{'signac-lsi-binary':'atac_compare','snapatac2-spectral-binary':'atac_compare'})]
    files={str(ROOT/'biopack/standalone.py'):sha256(ROOT/'biopack/standalone.py')}
    for name in ('scmap_compare.py','singler_compare.py','atac_compare.py','experiment_judge.py'):
        files[str(ROOT/'evaluation'/name)]=sha256(ROOT/'evaluation'/name)
    for selection,reference,_ in mapping:
        selected=STUDY/selection/'lock.json';files[str(selected)]=sha256(selected)
        source=read_json(selected);ds=source['datasets'][0]
        for method in source['methods']:
            native=STUDY/reference/ds['id']/method['id']
            if method['id']=='signac-lsi-binary':native=STUDY/'atac-reference-recovery-01/reference'
            for p in native.glob('*.tsv'):files[str(p)]=sha256(p)
    record=dict(status='waiting_for_all_recorded_fits',planned_docker_analyses=6,runs=[],files=files,driver_sha256=sha256(__file__),
        singularity_standalone='not_run_native_executable_unavailable',apptainer_standalone='not_run',new_independent_native_fits=0,
        original_references='Reuse immutable independently executed references; no refitting or modified tolerance',
        new_datasets=0,human_control='not_run')
    write_json(out/'report.json',record);start=time.monotonic()
    try:
        gate=SSD/'generated-arena-increment-03/report.json'
        while not gate.exists() or read_json(gate)['status'] not in ('passed','failed','incomplete','blocked'):
            require(time.monotonic()-start<432000,'E_UPSTREAM_TIMEOUT','Bounded five-day wait expired');time.sleep(10)
        delivery=STUDY/'portable-initial-methods-01';index=read_json(delivery/'delivery-index.json')
        require(index['status']=='prepared_shared_artifacts_not_new_runtime_validation','E_DELIVERY','Portable initial method packages incomplete')
        bundles={m['tool_id']:(delivery/g['folder']/m['bundle'],m['sha256']) for g in index['groups'] for m in g['methods']}
        require(process.wsl_distribution(),'E_RUNTIME','This recorded launcher experiment requires the dedicated existing Linux transport')
        record.update(status='running',delivery_index_sha256=sha256(delivery/'delivery-index.json'));write_json(out/'report.json',record)
        with process.runtime_session():
            for selection,reference,comparators in mapping:
                lock=read_json(STUDY/selection/'lock.json');dataset=lock['datasets'][0];rp=Path(dataset['request']);verify_files(dataset['files'])
                request=read_json(rp)
                require(all(not Path(d['path']).is_absolute() and '\\' not in d['path'] for d in request['inputs'].values()),'E_PATH','Standalone test requires original portable input layout')
                for method in lock['methods']:
                    item=dict(method=method['id'],dataset=dataset['id'],runtime='docker',status='not_run',request_sha256=sha256(rp));record['runs'].append(item)
                    target=out/method['id'];temporary=ROOT/'.runtime/portable-launcher-temp-02'/method['id'];temporary.mkdir(parents=True,exist_ok=False)
                    try:
                        idle();verify_files(files);bundle,expected=bundles[method['id']]
                        require(sha256(bundle)==expected and sha256(bundle.parent/'run.py')==files[str(ROOT/'biopack/standalone.py')],'E_FROZEN','Delivered bundle or runner changed')
                        item.update(status='running',output=str(target),bundle_sha256=expected);write_json(out/'report.json',record)
                        cmd=['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec','env',
                             'TMPDIR='+process.linux_path(str(temporary)),'python3',process.linux_path(str(bundle.parent/'run.py')),
                             '--bundle',process.linux_path(str(bundle)),'--request',process.linux_path(str(rp)),
                             '--output',process.linux_path(str(target)),'--runtime','docker']
                        tick=time.monotonic()
                        with (out/(method['id']+'.launcher.log')).open('wb') as log:
                            child=process.Popen(cmd,stdout=log,stderr=process.STDOUT)
                            try:code=child.wait(timeout=request['execution']['timeout_seconds']+120)
                            except process.TimeoutExpired:
                                child.kill();child.wait();item['cleanup']=stop_owned(temporary);raise
                        item.update(returncode=code,elapsed_seconds=time.monotonic()-tick)
                        result=read_json(target/'result.json');require(code==0 and result['status']=='passed','E_EXECUTION','Standalone analysis failed')
                        _,data=validate_inputs(request,rp.parent);validate_output(request,data,result['outputs']['core'],target);del data
                        native=STUDY/reference/dataset['id']/method['id']
                        if method['id']=='signac-lsi-binary':native=STUDY/'atac-reference-recovery-01/reference'
                        if method['id'] in comparators:comparison=importlib.import_module(comparators[method['id']]).compare(target,native)
                        else:comparison=native_bulk(target,native,dict(effect='log2FoldChange' if method['family']=='pydeseq2' else 'logFC',
                            statistic='stat' if method['family']=='pydeseq2' else 'F',pvalue='pvalue' if method['family']=='pydeseq2' else 'PValue',
                            padj='padj' if method['family']=='pydeseq2' else 'FDR'))
                        item.update(status='passed',comparison=comparison,result_sha256=sha256(target/'result.json'))
                    except Exception as exc:item.update(status='failed',code=getattr(exc,'code','E_LAUNCHER'),error=str(exc))
                    write_json(out/'report.json',record);print(method['id'],item['status'],flush=True)
            verify_files(files)
        record['status']='passed_docker_standalone_only' if len(record['runs'])==6 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_LAUNCHER'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-start;write_json(out/'report.json',record)


if __name__=='__main__':main()

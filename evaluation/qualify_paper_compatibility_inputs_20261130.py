"""Freeze and run unchanged original algorithms on additional complete cohorts."""
from pathlib import Path
from datetime import datetime,timezone
import os,sys,time,uuid
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.interfaces.registry import interface_scope
from biopack.validation import validate_inputs


def main():
    art=ROOT/'artifacts/gpb-capability-execution-20261130';data=Path('D:/BioPack/gpb-capability-study-20261130/paper-compatibility-inputs-01')
    out=art/'paper-compatibility-native-01';out.mkdir(exist_ok=False)
    scenarios={}
    for case in ('recent','historical'):
        folder=out/case;folder.mkdir();(folder/'output').mkdir()
        protocol=art/('recent-bulk-protocol-03' if case=='recent' else 'historical-protocol-03')
        req=read_json(protocol/'request.json');req['inputs']['matrix'].update(path=str(data/(case+'.h5ad')),sha256=sha256(data/(case+'.h5ad')))
        write_json(folder/'request.json',req);interfaces=read_json(protocol/'interfaces.json');write_json(folder/'interfaces.json',interfaces)
        with interface_scope(interfaces):validate_inputs(req,folder)
        py=ROOT/f'evaluation/gpb_{case}_paper_reference.py';text=py.read_text()
        if case=='historical':text=text.replace('Full deposited 20125-gene table differs from the unavailable author 77842-feature input','Complete fourth donor, all deposited 20125 genes; additional compatibility input, not the primary full-deposition case')
        (folder/'reference.py').write_text(text,encoding='utf8')
        if case=='recent':
            r=ROOT/'evaluation/gpb_recent_paper_reference.R';text=r.read_text().replace('Literal exclusion when low CPM occurs in at least six of all 31 deposited samples','Literal exclusion when low CPM occurs in at least six of the sixteen cultures in the two complete treatment arms')
            (folder/'reference.R').write_text(text,encoding='utf8')
        scenarios[case]=dict(request=str(folder/'request.json'),reference=str(folder/'output'),
            image_id='sha256:f68669fa91ffc462159e4aa4a4dbc6fe20dfb1259b663407eb9bac50a565713d' if case=='recent' else 'sha256:10186ad7778c1bc8db545d048d4fce5f9172ce06fd525e6abbc7982b93e46155',
            origin_reference_sha256=sha256(py),reference_change='Receipt wording only for the additional biological cohort; scientific calls and settings unchanged')
    files=[Path(__file__),data/'preparation.json',data/'recent.h5ad',data/'historical.h5ad']+[p for p in out.rglob('*') if p.is_file()]
    lock=dict(status='frozen_before_secondary_native_fits',created_utc=datetime.now(timezone.utc).isoformat(),cases=scenarios,files={str(p):sha256(p) for p in files},
        purpose='Check dimension-independent legal inputs; not new independent biological studies and not a replacement for the full primary real inputs')
    write_json(out/'lock.json',lock)
    for case,row in scenarios.items():
        folder=out/case;req=read_json(row['request']);tag='paper-compatibility-'+uuid.uuid4().hex
        record=dict(status='running',protocol_sha256=sha256(out/'lock.json'),started_utc=datetime.now(timezone.utc).isoformat(),case=case)
        write_json(folder/'report.json',record);start=time.monotonic()
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m','--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=1024m','--label','biopack.experiment='+tag]
        for k,v in dict(HOME='/tmp',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMBA_NUM_THREADS='1',MPLCONFIGDIR='/tmp/mpl',NUMBA_CACHE_DIR='/tmp/numba').items():cmd+=['-e',k+'='+v]
        for p,target in [(folder/'reference.py','/reference.py'),(folder/'request.json','/request.json'),(data/(case+'.h5ad'),'/input.h5ad')]:cmd+=['--mount',f'type=bind,source={p},target={target},readonly']
        if case=='recent':cmd+=['--mount',f'type=bind,source={folder/"reference.R"},target=/reference.R,readonly']
        cmd+=['--mount',f'type=bind,source={folder/"output"},target=/output','--entrypoint','python' if case=='recent' else '/opt/paper2020/bin/python',row['image_id'],'-I','/reference.py','--input','/input.h5ad','--output','/output']
        if case=='recent':cmd+=['--request','/request.json']
        try:
            with (folder/'native.log').open('wb') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=req['execution']['timeout_seconds']+60)
            require(r.returncode==0,'E_REFERENCE','Original secondary call failed')
            verify_files(lock['files']);record.update(status='passed_native_qualification',returncode=r.returncode,outputs={p.name:sha256(p) for p in (folder/'output').iterdir() if p.is_file()})
        except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.experiment='+tag],text=True,stderr=process.DEVNULL,timeout=45).split()
            for cid in ids:process.run(['docker','rm','-f',cid],capture_output=True,timeout=30)
            record.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat());write_json(folder/'report.json',record)
        print(case,record['status'],flush=True)


if __name__=='__main__':main()

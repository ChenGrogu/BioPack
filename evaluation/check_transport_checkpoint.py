"""Actual nonzero native-process fixture; verify V3 durable ownership/exit capture."""
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,write_json,read_json,sha256,require
from evaluation.bounded_native_container_v3 import run
from evaluation.formal_serial_recovery_v3 import idle


def main():
    out=ROOT/'artifacts/training-recovery-20261127/transport-checkpoint-01';out.mkdir(exist_ok=False)
    image='sha256:9c185163f0385864d05c5b99dbe23feeb14b06c273a69707b1433bd5e7894096'
    row=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),image_id=image,
             new_scientific_fits=0,fixture='Native Python deliberately exits 7; no analysis',
             source_sha256=sha256(__file__),wrapper_sha256=sha256(ROOT/'evaluation/bounded_native_container_v3.py'))
    count=0
    def checkpoint():
        nonlocal count
        write_json(out/f'checkpoint-{count}.json',row);count+=1
        write_json(out/'report.json',row)
    write_json(out/'report.json',row)
    try:
        idle()
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
             '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','128m',
             '--entrypoint','/opt/reference-env/bin/python',image,'-c','import sys; sys.exit(7)']
        with process.runtime_session(),(out/'runtime.log').open('w',encoding='utf8') as log:
            result=run(cmd,log,30,row,checkpoint=checkpoint)
        launch=read_json(out/'checkpoint-0.json')
        require(result.returncode==7 and row['container_state']['ExitCode']==7
                and row['container_state']['OOMKilled'] is False and row['cleanup']['returncode']==0,
                'E_FIXTURE','Actual nonzero exit/state/cleanup did not match')
        require(launch['owner_label']==row['owner_label'] and launch['command']==row['command']
                and 'returncode' not in launch and count==2,'E_FIXTURE','Ownership checkpoint incomplete')
        row['status']='passed'
    except Exception as e:row.update(status='failed',code=getattr(e,'code','E_FIXTURE'),error=str(e))
    row['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(out/'report.json',row)
    print(row['status'],flush=True)


if __name__=='__main__':main()

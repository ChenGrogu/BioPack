"""Check actual Word artifacts and retain validator exits without claiming rendering."""
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,os

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'manuscript/capability-20261130-final-01'
PYTHON=Path('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe')
VALIDATOR=Path('C:/Users/gerra/.agents/skills/docx/scripts/office/validate.py')

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check(stem):
    source=OUT/(stem+'.docx');log=OUT/(stem+'-validation-02.log')
    with log.open('xb') as stream:
        result=subprocess.run([str(PYTHON),'-X','utf8',str(VALIDATOR),str(source)],stdout=stream,stderr=subprocess.STDOUT,
            env=dict(os.environ,PYTHONPATH='D:/BioPack/gpb-capability-study-20261130/document-validation-deps'),timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return dict(document=source.name,sha256=sha(source),returncode=result.returncode,
        status='passed' if result.returncode==0 else 'failed',log=log.name,log_sha256=sha(log))

def main():
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(check,['manuscript','supplementary-methods','table1']))
    record=dict(status='passed_structural_validation' if all(r['returncode']==0 for r in rows) else 'failed_structural_validation',
        created_utc=datetime.now(timezone.utc).isoformat(),documents=rows,validator=str(VALIDATOR),validator_sha256=sha(VALIDATOR),
        prior_validation_receipt=dict(path=str(OUT/'word-validation.json'),sha256=sha(OUT/'word-validation.json'),failure='Validator import blocked by missing defusedxml; document bytes unchanged'),dependency='defusedxml==0.7.1; installed into isolated D-drive target',word_visual_rendering='not_run',scope='OOXML/package structural checks only; final pagination remains for author review',script_sha256=sha(__file__))
    with (OUT/'word-validation-02.json').open('x',encoding='utf8') as f:json.dump(record,f,indent=2);f.write('\n')
    print(json.dumps(record))
    assert record['status']=='passed_structural_validation'
    with (OUT/'checksums-02.json').open('x',encoding='utf8') as f:
        json.dump({p.name:sha(p) for p in OUT.iterdir() if p.is_file()},f,indent=2);f.write('\n')

if __name__=='__main__':main()

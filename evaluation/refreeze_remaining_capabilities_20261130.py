"""Explicit development re-freeze after queue-start placement changed; no scientific change."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,shutil,argparse
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--method',required=True);kind=p.parse_args().method
    old=ROOT/f'artifacts/gpb-capability-execution-20261130/{kind}-selection-01';new=old.with_name(kind+'-selection-02');new.mkdir(exist_ok=False)
    for f in old.iterdir():
        if f.is_file() and f.name!='lock.json':shutil.copyfile(f,new/f.name)
    lock=json.loads((old/'lock.json').read_text());files=lock['files']
    old_driver=str(ROOT/'evaluation/run_remaining_capability_20261130.py');files.pop(old_driver)
    driver=ROOT/'evaluation/run_remaining_capability_20261130_v2.py';files[str(driver)]=sha(driver)
    for f in old.iterdir():
        if f.name!='lock.json' and str(f) in files:files.pop(str(f));files[str(new/f.name)]=sha(new/f.name)
    files[str(old/'lock.json')]=sha(old/'lock.json');files[str(Path(__file__))]=sha(__file__)
    lock.update(created_utc=datetime.now(timezone.utc).isoformat(),parent_lock_sha256=sha(old/'lock.json'),development_change='Queue before source submission/model budget; failed WNN preflight01 retained. No input, scientific parameter, original script or comparator changed.')
    (new/'lock.json').write_text(json.dumps(lock,indent=2)+'\n')
    print('frozen',kind,sha(driver))
if __name__=='__main__':main()

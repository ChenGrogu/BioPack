"""Separate development replay; cannot replace the four frozen original rows."""
from datetime import datetime,timezone
from pathlib import Path
import copy
import os
import sys
ORIGIN=Path(__file__).resolve().parents[1]
CONTROLLER=ORIGIN/'.development/gpb-prospective-084rc3'
sys.path.insert(0,str(CONTROLLER));os.environ['BIOPACK_ROOT']=str(CONTROLLER)
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.experiment_freeze import freeze


def main():
    base=ORIGIN/'artifacts/gpb-prospective-20261129';original=base/'selection-01/lock.json'
    batch=read_json(base/'batch-01/batch.json')
    require(batch['status']=='completed_four_frozen_attempts','E_PREREQUISITE','Finish original four rows unchanged before development replay')
    old=read_json(original);verify_files(old['files'])
    manifest=read_json(base/'selection-01/manifest.json')
    case=copy.deepcopy(next(c for c in manifest['cases'] if c['id']=='pyscn'))
    require(case.pop('native_python_executable')=='/usr/local/bin/python','E_ENVIRONMENT','Only redundant same-interpreter binding is addressed')
    out=base/'inherited-replay-selection-01';out.mkdir(exist_ok=False)
    case['runtime_job_root']=str(base/'inherited-runtime-jobs')
    case['goal']+='\nExecution clarification: the original package is in the inherited /usr/local/bin/python, the same interpreter as the protocol bridge. No separate native interpreter binding is configured. Reuse this fixed installed commit; a same-number PyPI release is not a replacement for that source revision.'
    manifest.update(stage='post_failure_development_inherited_environment_replay',created_utc=datetime.now(timezone.utc).isoformat(),
        cases=[case],execution_order=[dict(case='pyscn',arm=a,status='not_run') for a in ['generic_agent','full']],
        original_lock_sha256=sha256(original),original_batch_sha256=sha256(base/'batch-01/batch.json'),
        manual_intervention='Remove unnecessary explicit native interpreter binding for both arms; public execution clarification added equally. No adapter edits or changes to scientific data/parameters/comparators.',
        eligibility='Previously exposed method, post-outcome development replay; not a fresh heldout comparison',
        reason='Generic original failed on a native pin declaration rule it had not been told; original comparison limitation is retained',
        source_selection='Previously selected annotation workflow only; post-outcome development follow-up',
        order_seed=None,order_policy='Preserve the original relative annotation-arm order',
        stop_policy='Same per-attempt budget as original; two new attempts only, all terminal states retained')
    case['references'][0]['files'][str(Path(__file__))]=sha256(__file__)
    driver=ORIGIN/'evaluation/run_gpb_inherited_replay_20261129.py'
    case['references'][0]['files'][str(driver)]=sha256(driver)
    case['references'][0]['files'][str(base/'comparison-limitation-01.json')]=sha256(base/'comparison-limitation-01.json')
    write_json(out/'manifest.json',manifest)
    print(freeze(out/'manifest.json',out/'lock.json'),flush=True)


if __name__=='__main__':main()

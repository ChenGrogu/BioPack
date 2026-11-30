"""Two bounded development packaging replays; original primary outcomes stay fixed."""
import copy
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.experiment_supervisor_recovery import supervise
from evaluation.experiment_judge import judge
from evaluation.formal_serial_recovery_v3 import idle

OUT=ROOT/'artifacts/failure-completion-20261127'
STUDY=Path('D:/BioPack/formal-study-20261125')


def main():
    destination=OUT/'full-replay-01';destination.mkdir(exist_ok=False)
    original_path=STUDY/'heldout-selection-01/lock.json';original=read_json(original_path)
    activation=read_json(ROOT/'.development/controller-repair-01/activation.json')
    allowed={str((ROOT/row['path']).resolve()) for row in activation['changes']}
    frozen={};changed=[];excluded=[]
    for raw,expected in original['files'].items():
        path=Path(raw).resolve()
        # MACS3 is not reselected. Its large inputs are unnecessary to these two cases.
        if path.is_relative_to(STUDY/'heldout-public-inputs-01/macs3'):
            excluded.append({'path':str(path),'sha256':expected});continue
        actual=sha256(path)
        if actual!=expected:
            require(str(path) in allowed,'E_FROZEN','Unexplained change to prior frozen material: '+str(path))
            changed.append({'path':str(path),'prior_sha256':expected,'development_sha256':actual})
        frozen[str(path)]=actual
    for path in (ROOT/'biopack').rglob('*.py'):
        if '__pycache__' not in path.parts and '_resources' not in path.parts:frozen[str(path.resolve())]=sha256(path)
    for path in [Path(__file__),ROOT/'evaluation/experiment_onboarding_recovery.py',ROOT/'evaluation/experiment_supervisor_recovery.py']:
        frozen[str(path.resolve())]=sha256(path)
    lock=copy.deepcopy(original)
    lock.update(stage='poststudy_full_development_replay_not_heldout',arms=['full'],
        cases=[next(c for c in original['cases'] if c['id']==name) for name in ('limma_voom','scpred')],
        files=frozen,primary_lock=str(original_path),primary_lock_sha256=sha256(original_path),
        changes=changed,excluded_unselected_inputs=excluded,scientific_references_changed=False,
        budgets_changed=False,manual_adapter_edits=False,primary_outcomes_changed=False,
        disclosure='Already exposed methods; current 0.8.1 controller and bounded descriptor feedback. New development attempts, not a causal comparison or new heldout success.',
        execution_order=[{'case':name,'arm':'full'} for name in ('limma_voom','scpred')],planned_rows=2)
    write_json(destination/'lock.json',lock)
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),lock_sha256=sha256(destination/'lock.json'),
        primary_lock_sha256=sha256(original_path),primary_outcomes_changed=False,heldout=False,attempts=[],
        model='gpt-6-astra',manual_adapter_edits=False,human_control_measurements=0)
    def save():write_json(destination/'report.json',report)
    save()
    try:
        for case in lock['cases']:
            idle();require(shutil.disk_usage(ROOT).free>12*1024**3,'E_HOST_STORAGE','Keep 12 GiB internal reserve')
            verify_files(frozen)
            attempt=destination/(case['id']+'__full_recovery')
            row=dict(case=case['id'],status='running',output=str(attempt));report['attempts'].append(row);save()
            tick=time.monotonic()
            with process.runtime_session():
                supervision=supervise(destination/'lock.json',case['id'],'full',attempt)
                verdict=destination/(attempt.name+'.external-judge.json')
                result=judge(destination/'lock.json',case['id'],attempt,verdict)
            row.update(status=result['status'],fidelity=result['fidelity'],budget_compliant=result['budget_compliant'],
                supervision=supervision['status'],external_judge=str(verdict),external_judge_sha256=sha256(verdict),
                elapsed_seconds=time.monotonic()-tick)
            save();print(case['id'],row['status'],flush=True)
        report['status']='completed_development_replays'
    except Exception as exc:report.update(status='incomplete',code=getattr(exc,'code','E_REPLAY'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'],flush=True)


if __name__=='__main__':main()

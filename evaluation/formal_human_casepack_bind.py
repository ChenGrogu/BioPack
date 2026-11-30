"""Bind public case material and the common runtime, without starting humans."""
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');ssd=ROOT/'artifacts/formal-recovery-20261126'
    out=ssd/'human-casepack-binding-01';out.mkdir(exist_ok=False)
    record=dict(status='waiting_for_frozen_public_casepacks',human_measurements='not_run',packets=[])
    write_json(out/'report.json',record);start=time.monotonic()
    try:
        ready=study/'heldout-selection-01/preparation-receipt.json'
        while not ready.is_file():
            require(time.monotonic()-start<172800,'E_UPSTREAM_TIMEOUT','Bounded48h wait expired');time.sleep(10)
        lock_path=ready.parent/'lock.json';lock=read_json(lock_path)
        runtime=study/'human-public-runtime-01';bridge=read_json(runtime/'manifest.json')
        for relative,item in bridge['common_source_files'].items():
            require(sha256(runtime/'runtime'/relative)==item['sha256'],'E_CHECKSUM','Human public runtime changed')
            if item['original'] in lock['files']:require(lock['files'][item['original']]==item['sha256'],'E_FROZEN','Human public bridge differs from automatic frozen version')
            require(sha256(item['original'])==item['sha256'],'E_FROZEN','Human/automatic common runtime has diverged')
        archive=read_json(runtime/'archive-index.json');require(sha256(runtime/archive['path'])==archive['sha256'],'E_CHECKSUM','Public runtime archive changed')
        index=read_json(study/'human-casepacks-01/index.json')
        dest=study/'human-casepacks-bound-01';dest.mkdir(exist_ok=False)
        for case in index['cases']:
            public=Path(case['manifest']);require(sha256(public)==case['sha256'],'E_CHECKSUM','Public case changed')
            record_path=dest/(case['case']+'.json')
            write_json(record_path,dict(case=case['case'],status='prepared_not_issued',automatic_lock_sha256=sha256(lock_path),
                public_case_manifest=dict(path=str(public),sha256=sha256(public)),public_runtime_manifest=dict(path=str(runtime/'manifest.json'),sha256=sha256(runtime/'manifest.json')),
                public_runtime_archive=dict(path=str(runtime/archive['path']),sha256=archive['sha256']),
                external_human_judge=dict(path=str(ROOT/'evaluation/human_external_judge.py'),sha256=sha256(ROOT/'evaluation/human_external_judge.py')),
                human_measurements='not_run',operator_id=None,assistance_policy='Main human group excludes code-generation LLM; actual use goes in separate assisted group',
                instructions='Operator uses this bound JSON as --casepack for the activity journal. Coordinator issues only public material, not hidden evaluators/references or other arm adapters.'))
            record['packets'].append(dict(case=case['case'],path=str(record_path),sha256=sha256(record_path),status='prepared_not_issued'))
        record['status']='prepared_not_issued'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_PACKET'),error=str(exc))
    write_json(out/'report.json',record);print(record['status'])


if __name__=='__main__':main()

"""Path-only handoff bridge for unchanged Linux operator journals.

The original judge and its scientific comparisons remain unchanged. The journal's
absolute casepack path can belong to a different computer; an explicitly supplied
local copy must have the exact original hash before the same policy gates apply.
"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from evaluation import human_external_judge as original


def relocated_review(folder,case,limit,lock,packet):
    journal,rows=original.events(folder);summary=original.activity_report(folder)
    require(summary['status']=='stopped','E_HUMAN_INCOMPLETE','Real operator must finish the activity journal')
    require(rows and len(rows)>=2,'E_HUMAN_INCOMPLETE','A start and stop activity interval are required')
    require(journal['assistance_policy'] in ('no_code_generation_llm','human_plus_llm'),'E_HUMAN_POLICY','Unknown assistance group')
    packet=Path(packet)
    require(sha256(packet)==journal['casepack_sha256'],'E_FROZEN','Relocated casepack differs from the originally issued bytes')
    public=read_json(packet);require(public['case']==case,'E_CASE','Operator journal belongs to another case')
    require(public['automatic_lock_sha256']==sha256(lock),'E_FROZEN','Human packet does not bind the same frozen experiment')
    require(summary['closed_wall_seconds']<=limit,'E_HUMAN_BUDGET','Real recorded wall budget exceeded; retain as over-budget result')
    return dict(activity=summary,assistance=journal['assistance_policy'],operator_id=journal['operator_id'],
        identity_and_assistance_evidence='operator_declared_not_independently_proven',casepack_manifest_sha256=journal['casepack_sha256'])


def judge(lock,case,submission,journal,output,packet):
    original_path=Path(original.__file__)
    require(sha256(original_path)=='443ead197699e8c3fee2a62c3337e29739210f4c0cb114dd198cc8da2648aff1',
            'E_FROZEN','Original human judge changed')
    previous=original.review_journal
    try:
        original.review_journal=lambda folder,case,limit,lock:relocated_review(folder,case,limit,lock,packet)
        result=original.judge(lock,case,submission,journal,output)
    finally:original.review_journal=previous
    write_json(Path(output)/'transport-compatibility.json',dict(wrapper_sha256=sha256(__file__),original_judge_sha256=sha256(original_path),
        kind='Explicit relocation, verified against original journal casepack hash',casepack=str(packet),casepack_sha256=sha256(packet),
        journal_modified=False,scientific_comparator_modified=False,status=result['status']))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('lock','case','submission','journal','output','relocated-casepack'):p.add_argument('--'+key,required=True)
    a=p.parse_args();print(judge(a.lock,a.case,a.submission,a.journal,a.output,a.relocated_casepack)['status'])

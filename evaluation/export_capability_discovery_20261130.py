"""Retain discovered but unselected or unmatched uses in the study supplement.

These are agent observations, not independently labelled classification scores.
No match or successful selected workflow implies support for an entire package.
"""
from pathlib import Path
import argparse,csv,hashlib,json


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--summary',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    summary=read(a.summary);rows=[];documents=[];missing=[]
    for attempt in summary['attempts']:
        assert attempt['status'] not in ('running','queued'), 'Attempt still running'
        report=Path(attempt['path']);assert sha(report)==attempt['sha256'], 'Attempt snapshot is stale'
        path=report.parent/'package/classification.json'
        if not path.exists():
            missing.append(dict(method=attempt['method'],attempt=attempt['attempt'],status=attempt['status'],reason='No classification document produced',report=str(report)))
            continue
        classification=read(path);statepath=path.with_name('state.json');state=read(statepath) if statepath.exists() else {}
        documents.append(dict(method=attempt['method'],attempt=attempt['attempt'],path=str(path),sha256=sha(path),classification=classification))
        for capability in classification.get('capabilities',[]):
            cid=capability.get('capability_id');execution=state.get('capabilities',{}).get(cid,{})
            rows.append(dict(method=attempt['method'],attempt=attempt['attempt'],attempt_status=attempt['status'],
                capability_id=cid,name=capability.get('name'),entrypoint=capability.get('entrypoint'),
                matching_status=capability.get('status'),contract_id=capability.get('contract_id'),
                execution_status=execution.get('status','not_run'),delivery_status=execution.get('delivery_status','not_run'),
                classification_path=str(path),classification_sha256=sha(path)))
    out=Path(a.output);out.mkdir(exist_ok=False)
    fields=['method','attempt','attempt_status','capability_id','name','entrypoint','matching_status','contract_id','execution_status','delivery_status','classification_path','classification_sha256']
    with (out/'capabilities.tsv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter='\t');w.writeheader();w.writerows(rows)
    (out/'classifications.json').write_text(json.dumps(documents,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'report.json').write_text(json.dumps(dict(status='exported_observed_discovery',summary=str(Path(a.summary).resolve()),summary_sha256=sha(a.summary),attempts=len(summary['attempts']),classification_documents=len(documents),capability_observations=len(rows),missing_classification=missing,classification_accuracy=None,scope='Agent observations from development attempts; repeated capabilities are not distinct methods or independently graded classification trials.'),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({p.name:sha(p) for p in out.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(len(documents),'classification documents;',len(rows),'observed capabilities')


if __name__=='__main__':main()

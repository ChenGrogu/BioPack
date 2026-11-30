"""Summarize actual application cases without double-counting recoveries."""
from pathlib import Path
import sys
import yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files

STUDY=Path('D:/BioPack/formal-study-20261125')


def unique_successes(reports,expected):
    passed={};attempts=[]
    for source,report in reports:
        require(report['status']!='running','E_UPSTREAM','Do not summarize an active verification')
        for row in report['runs']:
            key=(row['contract_id'],row['request_sha256'],row['runtime'])
            require(key in expected,'E_PROTOCOL','Unexpected application verification row')
            attempts.append(dict(source=str(source),key=list(key),status=row['status'],code=row.get('code'),error=row.get('error')))
            if row['status']=='passed':passed.setdefault(key,(source,row))
    return passed,attempts


def main():
    out=STUDY/'application-full-summary-01';out.mkdir(exist_ok=False)
    select=STUDY/'application-full-selection-01';protocol=read_json(select/'protocol.json');verify_files(protocol['files'])
    cases=[];files={str(select/'protocol.json'):sha256(select/'protocol.json')}
    for case in protocol['cases']:
        name=case['id'];job=STUDY/f'application-full-{name}-01';state=read_json(job/'state.json')
        files[str(job/'state.json')]=sha256(job/'state.json')
        manifests=yaml.safe_load((select/(name+'-sources.yaml')).read_text(encoding='utf8'))
        expected={(cid,sha256(req),runtime) for cid,requests in manifests['validation_requests'].items() for req in requests for runtime in ('docker','singularity')}
        paths=[STUDY/f'application-full-{name}-verification-01/report.json']
        if name=='wet_dry':paths.append(STUDY/'application-full-wet_dry-verification-02/report.json')
        reports=[(p,read_json(p)) for p in paths]
        for p,r in reports:
            require(r['protocol_sha256']==sha256(select/'protocol.json') and r['packaging_state_sha256']==sha256(job/'state.json'),'E_FROZEN','Application evidence changed')
            files[str(p)]=sha256(p)
        passed,attempts=unique_successes(reports,expected);rows=[]
        for key in sorted(expected):
            row=dict(contract_id=key[0],request_sha256=key[1],runtime=key[2],status='not_run')
            if key in passed:
                source,r=passed[key];dest=Path(r['output']);result=read_json(dest/'result.json');core=result['outputs']['core']
                require(result['status']=='passed' and sha256(dest/core['path'])==core['sha256'],'E_CHECKSUM','Core result changed')
                candidates=list(dest.parent.glob('original-'+dest.name+'/comparison.json'))
                require(len(candidates)==1 and sha256(candidates[0])==r['comparison_sha256'],'E_REFERENCE','Independent comparison changed')
                comparison=read_json(candidates[0]);require(comparison['status']=='passed' and comparison['scanpy_version']==case['scanpy_version'],'E_VERSION','Historical version comparison failed')
                row.update(status='passed',evidence=str(source),output=str(dest),image_id=r['image_id'],
                           core_sha256=core['sha256'],comparison_sha256=r['comparison_sha256'])
                files[str(dest/'result.json')]=sha256(dest/'result.json');files[str(candidates[0])]=r['comparison_sha256']
            rows.append(row)
        bundles=[];identities=set()
        for capability,value in state['capabilities'].items():
            if not value.get('bundle'):continue
            p=job/value['bundle'];b=read_json(p);identities.add(b['image_id']);files[str(p)]=sha256(p)
            artifact_rows={}
            for kind in ('docker_archive','sif'):
                artifact=b['artifacts'][kind];q=p.parent/artifact['path']
                require(artifact['status']=='passed' and sha256(q)==artifact['sha256'],'E_CHECKSUM','Delivery artifact changed')
                artifact_rows[kind]=dict(path=str(q),sha256=artifact['sha256'],size_bytes=q.stat().st_size,status='passed')
            bundles.append(dict(capability=capability,contract_id=b['contract_id'],bundle=str(p),image_id=b['image_id'],artifacts=artifact_rows))
        cases.append(dict(case=name,doi=case['doi'],historical_scanpy=case['scanpy_version'],
            status='passed_selected_workflows' if len(passed)==len(expected) else 'incomplete',
            selected_workflows=2,distinct_workflow_input_pairs=len({(k[0],k[1]) for k in expected}),
            planned_runtime_comparisons=len(expected),passed_unique_runtime_comparisons=len(passed),
            raw_attempted_rows=len(attempts),failed_attempts=[r for r in attempts if r['status']!='passed'],
            packaging_overall_status=state['status'],other_capabilities={k:v.get('status') for k,v in state['capabilities'].items() if not v.get('bundle')},
            bundles=bundles,same_version_workflows_share_image=len(identities)==1,runs=rows))
    record=dict(status='passed_selected_workflows' if all(r['status']=='passed_selected_workflows' for r in cases) else 'incomplete',
        cases=cases,files=files,driver_sha256=sha256(__file__),formal_heldout=False,whole_paper_reproduction=False,
        two_algorithm_comparison=False,human_expert_baseline='not_run',model_cost=None,
        scope='Two paper-specific historical Scanpy versions; two selected workflows on each complete PBMC input. Other reported paper workflows remain explicit gaps. Native SingularityCE in offline non-root Linux helper only.',
        recovery_policy='Keep failed attempts; count each paper/workflow/input/runtime once. No scientific source/request/tolerance changed for storage recovery.')
    write_json(out/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()

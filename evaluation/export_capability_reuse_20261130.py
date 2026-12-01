"""Audit and export existing same-request evidence without new scientific runs."""
from pathlib import Path
from datetime import datetime, timezone
import collections, csv, hashlib, json

ROOT=Path(__file__).resolve().parents[1]


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    source=ROOT/'artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json'
    original=read(source)
    assert original['status']=='terminal_arena_evidence' and original['all_cells_passed_independent_fidelity']
    rows=original['rows'];assert len(rows)==36
    checked={}
    def verify(path,expected):
        path=Path(path)
        if not path.is_absolute():path=ROOT/path
        path=path.resolve()
        if str(path) not in checked:checked[str(path)]=sha(path)
        assert checked[str(path)]==expected,'Retained evidence changed: '+str(path)
        return path
    for path,expected in original['sources'].items():verify(path,expected)
    groups=collections.defaultdict(list)
    exported=[]
    for row in rows:
        assert row['status']==row['independent_fidelity']=='passed'
        request=verify(row['request'],row['request_sha256'])
        req=read(request);assert req['contract_id']==row['contract_id']
        for desc in req['inputs'].values():
            if isinstance(desc,dict) and desc.get('path') and desc.get('sha256'):
                verify(request.parent/desc['path'],desc['sha256'])
        result=verify(Path(row['result_path'])/'result.json',row['result_sha256'])
        verify(row['evidence_report'],row['evidence_sha256'])
        assert read(result)['status']=='passed'
        groups[(row['contract_id'],row['request_sha256'])].append(row)
        exported.append({key:row[key] for key in ('contract_id','method','request','request_sha256','runtime','status','independent_fidelity','origin','new_execution','result_path','result_sha256','evidence_report','evidence_sha256')})
    assert len(groups)==6
    for group in groups.values():
        assert len(group)==6 and len({r['method'] for r in group})==3
        assert {r['runtime'] for r in group}=={'docker','singularity'}
        assert len({(r['method'],r['runtime']) for r in group})==6
    contracts=sorted({r['contract_id'] for r in rows});assert len(contracts)==2
    assert sum(bool(r['new_execution']) for r in rows)==20
    out=ROOT/'artifacts/gpb-capability-execution-20261130/reuse-supplement-01';out.mkdir(exist_ok=False)
    with (out/'same-request-runs.tsv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(exported[0]),delimiter='\t');writer.writeheader();writer.writerows(exported)
    report=dict(status='passed_retained_reuse_evidence_audit',created_utc=datetime.now(timezone.utc).isoformat(),
        source=dict(path=str(source),sha256=sha(source)),runtime_checks=36,unique_method_input_pairs=18,
        interface_ids=contracts,inputs_per_interface=3,methods_per_interface=3,
        new_executions_in_original_increment=20,reused_executions_in_original_increment=16,
        new_executions_in_this_audit=0,new_model_calls=0,checked_files=checked,
        scope='Earlier same-request reuse evidence, separate from the fixed 14-workflow capability denominator; not new fits, unseen automatic success or algorithm ranking',
        script_sha256=sha(__file__))
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    (out/'README.md').write_text('# Existing same-request reuse evidence\n\nTwo interfaces each retained three methods and three inputs, executed using Docker and SingularityCE helpers. For each interface/input, the six method/runtime calls cite exactly the same request checksum and verified data bytes. All 36 retained result and independent-comparison receipts passed.\n\nThe original increment contained 20 new executions and 16 reused results. This audit executes no scientific method. scmap and scPred appear in this earlier reuse collection but are not added to the fixed 14-workflow capability count. No biological ranking or independent-dataset count is inferred from runtime cells.\n',encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({p.name:sha(p) for p in out.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(report['status'],len(checked),'verified files; no new analysis')


if __name__=='__main__':main()

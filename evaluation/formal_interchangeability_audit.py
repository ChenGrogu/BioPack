"""Audit actual request/input/output bytes for the existing three arenas.

This is a retrospective integrity audit, not another fit or an independent
original-method comparison. Failed execution rows are kept in the inventory.
"""
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'
REPORTS=[STUDY/name/'report.json' for name in (
    'annotation-analysis-02','annotation-sif-analysis-01','bulk-analysis-01','bulk-sif-analysis-01',
    'atac-binary-analysis-01','atac-extra-sif-analysis-01','arena-added-analysis-01')]
REPORTS.append(SSD/'atac-sif-recovery-03/analysis/report.json')


def verify(path, expected, checked):
    path=Path(path).resolve()
    require(path.is_file(), 'E_INPUT_MISSING', 'Evidence file missing: '+str(path))
    key=(str(path), path.stat().st_size, path.stat().st_mtime_ns)
    if key not in checked:
        checked[key]=sha256(path)
    require(checked[key]==expected, 'E_CHECKSUM', 'Evidence file changed: '+str(path))
    return dict(path=str(path), sha256=expected, bytes=path.stat().st_size)


def core_path(directory, descriptor):
    directory=Path(directory).resolve(); target=(directory/descriptor['path']).resolve()
    require(target.is_relative_to(directory), 'E_PATH', 'Core result escapes its output directory')
    return target


def audit(row, lock, checked):
    data=next(d for d in lock['datasets'] if d['id']==row['dataset'])
    method=next(m for m in lock['methods'] if m['id']==row['method'])
    request=Path(data['request']); receipt=verify(request, row['request_sha256'], checked)
    require(data['request_sha256']==receipt['sha256'], 'E_REQUEST', 'Report and selected request differ')
    req=read_json(request)
    require(req['contract_id']==method['contract_id']==data['contract_id'], 'E_INCOMPATIBLE', 'Different interface IDs')
    inputs={}
    for role,d in req['inputs'].items():
        inputs[role]=verify(request.parent/d['path'], d['sha256'], checked)
        if d.get('index'):
            inputs[role]['index']=verify(request.parent/d['index'], d['index_sha256'], checked)
    out=Path(row['output']); result_file=out/'result.json'
    verify(result_file, row['result_sha256'], checked); result=read_json(result_file)
    provenance=read_json(out/'provenance.json')
    require(result['status']=='passed' and result['contract_id']==req['contract_id'], 'E_OUTPUT', 'Result status/interface differs')
    require(result['tool']==row['method'], 'E_METHOD', 'Output method identity differs')
    require(provenance['request_sha256']==receipt['sha256'], 'E_REQUEST', 'Runtime provenance used different request bytes')
    for role,d in req['inputs'].items():
        require(provenance['inputs'][role]['sha256']==d['sha256'], 'E_CHECKSUM', 'Runtime input differs')
    core=result['outputs']['core']; core_receipt=verify(core_path(out,core), core['sha256'], checked)
    return dict(status='passed_byte_integrity', dataset=row['dataset'], method=row['method'], family=method['family'],
        contract_id=req['contract_id'], runtime=row['runtime'], request=receipt, inputs=inputs,
        core=core_receipt, core_semantic_type=core['semantic_type'], core_format=core['format'],
        image_id=method['image_id'], reported_runtime_image=result.get('image_id'), version=result['version'],
        result_sha256=sha256(result_file), provenance_sha256=sha256(out/'provenance.json'),
        adapter_sha256=provenance.get('adapter_sha256'), output=str(out))


def group_rows(rows):
    grouped={}
    for row in rows:
        if row['status']!='passed_byte_integrity':continue
        key=(row['contract_id'],row['dataset'],row['runtime'])
        grouped.setdefault(key,[]).append(row)
    output=[]
    for (cid,dataset,runtime), items in sorted(grouped.items()):
        requests={r['request']['sha256'] for r in items}
        identities={tuple(sorted((k,v['sha256']) for k,v in r['inputs'].items())) for r in items}
        meanings={(r['core_semantic_type'],r['core_format']) for r in items}
        families={r['family'] for r in items}; enough=len(families)>=2
        same=len(requests)==len(identities)==len(meanings)==1
        output.append(dict(contract_id=cid,dataset=dataset,runtime=runtime,
            status='passed_byte_identity' if same and enough else 'failed_interchangeability',
            methods=sorted({r['method'] for r in items}), families=sorted(families),
            request_sha256=next(iter(requests)) if len(requests)==1 else None,
            input_sets=len(identities), output_semantics=sorted(meanings),
            distinct_oci_image_ids=sorted({r['image_id'] for r in items}),
            common_image=len({r['image_id'] for r in items})==1))
    return output


def collect(output):
    output.mkdir(parents=True,exist_ok=False); snapshots=output/'snapshots';snapshots.mkdir()
    rows=[];sources=[];checked={}
    for number,p in enumerate(REPORTS):
        destination=snapshots/str(number);destination.mkdir()
        for name in ('report.json','lock.snapshot.json'):
            (destination/name).write_bytes((p.parent/name).read_bytes())
        doc=read_json(destination/'report.json');lock=read_json(destination/'lock.snapshot.json')
        require(sha256(destination/'lock.snapshot.json')==doc['lock_sha256'], 'E_FROZEN', 'Analysis lock snapshot changed')
        sources.append(dict(path=str(p),sha256=sha256(destination/'report.json'),lock_sha256=sha256(destination/'lock.snapshot.json')))
        for index,row in enumerate(doc['runs']):
            item=dict(source_report=str(p),row_index=index,execution_status=row['status'],status='not_audited_failed_execution',
                      dataset=row['dataset'],method=row['method'],runtime=row['runtime'],errors=row.get('errors'))
            if row['status']=='passed':
                try:item.update(audit(row,lock,checked))
                except Exception as exc:item.update(status='failed_integrity_audit',code=getattr(exc,'code','E_AUDIT'),error=str(exc))
            rows.append(item)
    groups=group_rows(rows)
    record=dict(status='passed_integrity_audit' if all(r['status']!='failed_integrity_audit' for r in rows) and
        len(groups)==18 and all(r['status']=='passed_byte_identity' for r in groups) else 'incomplete_integrity_audit',
        captured_utc=datetime.now(timezone.utc).isoformat(),driver_sha256=sha256(__file__),sources=sources,runs=rows,groups=groups,
        expected_groups=18,group_unit='Three arenas × three datasets × two runtime transports; two original methods per group',
        whole_file_hashes_checked=len(checked),new_scientific_fits=0,independent_original_comparisons_added=0,
        interface_lifecycle_promotion=False,
        limitations=['Integrity of recorded inputs/outputs is not a new scientific content or original-method validation',
                     'Public output semantic tags were compared; numerical outputs need not equal across different methods',
                     'Repeated runtimes and same-study additional data are not new independent cohorts',
                     'Generated heldout methods are excluded here and will have a separate exact-request replay record'])
    write_json(output/'report.json',record)
    with (output/'same-request-groups.tsv').open('w',encoding='utf8',newline='') as f:
        fields=list(groups[0]) if groups else ['status']; writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t')
        writer.writeheader();writer.writerows(groups)
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--label',required=True);a=p.parse_args()
    require(re.fullmatch('[A-Za-z0-9_-]{1,60}',a.label),'E_PATH','Safe new audit label required')
    target=SSD/('interchangeability-audit-'+a.label);result=collect(target)
    print(dict(status=result['status'],path=str(target),groups=len(result['groups'])))

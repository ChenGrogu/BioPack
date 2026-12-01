"""Recheck retained package results for the three GPB display interfaces.

This is an index of already executed results, not an automatic-attempt success
denominator. Original failures and formal comparison remain separate evidence.
"""
from collections import defaultdict
import csv
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    out = ROOT / 'artifacts/gpb-implementation-20261129/core-evidence-index-01'
    out.mkdir(exist_ok=False)
    arena_path = ROOT / 'artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json'
    audit_path = ROOT / 'artifacts/formal-recovery-20261126/interchangeability-audit-01/report.json'
    arena = read_json(arena_path); audit = read_json(audit_path)
    checked = {}; rows = []; failures = []

    def check(path, expected=None):
        path = Path(path).resolve()
        key = str(path)
        if key not in checked:
            checked[key] = dict(sha256=sha256(path), bytes=path.stat().st_size)
        if expected:
            require(checked[key]['sha256'] == expected, 'E_CHECKSUM', 'Recorded evidence changed: ' + key)
        return checked[key]['sha256']

    sources = [dict(path=str(p), sha256=check(p)) for p in (arena_path, audit_path)]
    candidates = [dict(contract_id=r['contract_id'], method=r['method'], request=r['request'],
        request_sha256=r['request_sha256'], output=r['result_path'], result_sha256=r['result_sha256'],
        source_report=str(ROOT / r['evidence_report']), source_sha256=r['evidence_sha256'],
        historical_execution_status=r['status'], independent_fidelity=r['independent_fidelity'],
        original_index='recovered_arena', original_origin=r['origin']) for r in arena['rows']]
    for r in audit['runs']:
        if r.get('contract_id') != 'dimensionality_reduction/atac_binary_embedding@1.0.0':
            continue
        source = next(s for s in audit['sources'] if s['path'] == r['source_report'])
        candidates.append(dict(contract_id=r['contract_id'], method=r['method'],
            request=r['request']['path'], request_sha256=r['request']['sha256'], output=r['output'],
            result_sha256=r['result_sha256'], source_report=r['source_report'], source_sha256=source['sha256'],
            historical_execution_status=r['execution_status'], independent_fidelity='see_separate_original_comparison_reports',
            original_index='interchangeability_audit', original_origin='retained_result'))
    for r in candidates:
        row = dict(r, byte_integrity='not_run')
        try:
            check(r['source_report'], r['source_sha256']); check(r['request'], r['request_sha256'])
            request = read_json(r['request']); folder = Path(r['output'])
            check(folder / 'result.json', r['result_sha256'])
            result = read_json(folder / 'result.json'); provenance = read_json(folder / 'provenance.json')
            require(result['contract_id'] == request['contract_id'] == r['contract_id'], 'E_CONTRACT', 'Interface differs')
            require(result['tool'] == r['method'] and result['status'] == r['historical_execution_status'], 'E_EVIDENCE', 'Method/status differs')
            inputs = {}
            for role, d in request['inputs'].items():
                path = Path(r['request']).parent / d['path']
                inputs[role] = dict(path=str(path), sha256=check(path, d['sha256']), semantic_type=d['semantic_type'])
            core = result['outputs']['core']; check(folder / core['path'], core['sha256'])
            row.update(byte_integrity='passed', version=result['version'], runtime=result['runtime'],
                runtime_scope=provenance.get('runtime_scope', 'not_recorded'), image=result['image_id'],
                provenance_sha256=check(folder / 'provenance.json'), inputs=inputs,
                core_sha256=core['sha256'], core_semantic_type=core['semantic_type'])
        except Exception as exc:
            row.update(byte_integrity='failed', code=getattr(exc, 'code', 'E_AUDIT'), error=str(exc)); failures.append(row)
        rows.append(row)
    groups = defaultdict(list)
    for row in rows:
        groups[(row['contract_id'], row['request_sha256'])].append(row)
    grouped = [dict(contract_id=k[0], request_sha256=k[1], methods=sorted({r['method'] for r in v}),
        runtime_cells=len(v), byte_integrity='passed' if all(r['byte_integrity']=='passed' for r in v) else 'failed') for k,v in groups.items()]
    report = dict(status='passed_retained_evidence_integrity' if not failures else 'failed_integrity',
        created_utc=datetime.now(timezone.utc).isoformat(), source_reports=sources, rows=rows, groups=grouped,
        selected_runtime_cells=len(rows), verified_runtime_cells=len(rows)-len(failures),
        whole_files_checked=len(checked), files=checked, new_scientific_fits=0,
        new_independent_reference_fits=0, publication_automatic_attempt_denominator=False,
        original_formal_result='4 passed / 5 failed / 3 prerequisite-blocked; unchanged',
        interpretation='Selected retained package outputs, not all attempts. No rate of autonomous success or new biological cohorts.',
        limitations=['ATAC fidelity reports remain separate; this script does not recompute or infer them from exit status.',
                    'Repeated requests, methods, runtimes and studies are not independent biological replicates.',
                    'No new profile lifecycle promotion; binary and insertion ATAC interfaces are distinct.'])
    write_json(out / 'report.json', report)
    columns = ['contract_id','method','version','request_sha256','runtime','runtime_scope','image',
               'historical_execution_status','independent_fidelity','byte_integrity','core_semantic_type','core_sha256','output','source_report']
    with (out / 'method-runtime-evidence.tsv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter='\t', extrasaction='ignore')
        writer.writeheader(); writer.writerows(rows)
    print(report['status'], report['verified_runtime_cells'], '/', len(rows), 'files', len(checked))


if __name__ == '__main__':
    main()

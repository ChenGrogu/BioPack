"""Link existing MultiVI evidence without rerunning or replacing any verdict."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/gpb-capability-execution-20261129'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def receipt(path):
    p = Path(path).resolve()
    return {'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}


def main():
    original = ROOT / 'artifacts/formal-recovery-20261126/multiome-original-references-03'
    audit_path = ROOT / 'artifacts/native-followup-20261128/multivi-unobserved-audit-01.json'
    repeat_path = ROOT / 'artifacts/native-followup-20261128/series-01/report.json'
    manifest_path = Path('D:/BioPack/formal-study-20261125/multiome-selection-02/manifest.json')
    original_report = read(original / 'report.json')
    audit = read(audit_path)
    repeat = next(r for r in read(repeat_path)['stages'] if r['id'] == 'multivi_unobserved')
    selected = read(manifest_path)['methods'][0]
    assert repeat['completed_native_fit'] and repeat['returncode'] == 0
    assert audit['historical_fidelity_failure_retained']
    assert audit['native_comparisons']['historical_unobserved']['status'] == 'failed'
    assert audit['retained_adapter_comparison']['status'] == 'passed'
    assert selected['sif'] is None and selected['oci_archive'] is None
    rows = []
    for record in original_report['runs']:
        result_path = Path(record['output']) / 'adapter-result-copy/result.json'
        result = read(result_path)
        provenance_path = result_path.with_name('provenance.json')
        provenance = read(provenance_path)
        assert result['status'] == 'passed' and result['runtime'] == 'docker'
        assert result['version'] == '1.4.2' and result['image_id'] == selected['image_id']
        output_receipts = []
        for descriptor in result['outputs'].values():
            if not isinstance(descriptor, dict) or not descriptor.get('path'):
                continue
            output_file = (result_path.parent / descriptor['path']).resolve()
            assert output_file.is_relative_to(result_path.parent.resolve())
            measured = receipt(output_file)
            assert measured['sha256'] == descriptor['sha256']
            output_receipts.append(measured)
        assert output_receipts
        second = record['dataset'] == 'pbmc_granulocyte_sorted_10k'
        assert record['status'] == ('failed' if second else 'passed')
        rows.append({
            'dataset': record['dataset'], 'docker_analysis': 'passed',
            'historical_original_comparison': record['status'],
            'later_unobserved_repeat_comparison': 'passed' if second else 'not_run',
            'analysis_seconds': provenance.get('runtime_elapsed_seconds'),
            'result': receipt(result_path), 'provenance': receipt(provenance_path),
            'outputs': output_receipts,
        })
    assert len(rows) == 2 and len({r['dataset'] for r in rows}) == 2
    report = {
        'status': 'evidence_reconciled_incomplete_delivery',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'version': '1.4.2', 'image_id': selected['image_id'],
        'contract_id': selected['contract_id'],
        'new_scientific_fits': 0, 'new_images': 0,
        'docker_analysis': 'passed', 'historical_fidelity': 'failed',
        'later_unobserved_repeat_fidelity': 'passed',
        'historical_discrepancy_root_cause': audit['root_cause'],
        'oci_archive': 'not_run', 'sif_build': 'not_run',
        'singularity_runtime': 'not_run', 'direct_hpc_runtime': 'not_run',
        'complete_workflow_delivery': 'not_run',
        'rows': rows,
        'later_repeat_seconds': repeat['elapsed_seconds'],
        'sources': [receipt(original / 'report.json'), receipt(audit_path), receipt(repeat_path), receipt(manifest_path)],
        'interpretation': 'Two retained Docker analyses completed. The historical second-input comparison remains failed; a separately recorded original repeat agrees with its adapter output. No old verdict is replaced. Archives and SIF execution remain uncompleted. This method is not counted as fully delivered or newly automatically packaged.',
        'next_steps': [
            'Preserve the historical mismatch and separately define any new development comparison before execution.',
            'Export the fixed OCI image, convert and checksum a native SIF, and execute both complete requests within declared budgets.',
            'Compare each new SIF result with the corresponding fixed reference and retain every failure.',
        ],
    }
    out = BASE / 'multivi-evidence-reconciliation-01'
    out.mkdir(exist_ok=False)
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    (out / 'checksums.json').write_text(json.dumps({'report': receipt(out / 'report.json'), 'script': receipt(__file__)}, indent=2), encoding='utf8')
    print(json.dumps({k: report[k] for k in ['status', 'docker_analysis', 'historical_fidelity', 'singularity_runtime', 'new_scientific_fits']}))


if __name__ == '__main__':
    main()

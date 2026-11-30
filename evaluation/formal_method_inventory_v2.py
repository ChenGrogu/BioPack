"""Manuscript method metadata from pinned records, without promoting support.

This does not fit a model, discover new methods or alter the selection. Twelve
primary families remain separate from supporting tools and application versions.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT/'artifacts/formal-recovery-20261126'
DEVELOPMENT = [
    ('annotation-selection-02', 'scrna', 'R', 'scrna-shared-images-02'),
    ('bulk-selection-01', 'bulk_rna', 'mixed_per_method', 'bulk-shared-images-01'),
    ('atac-binary-selection-01', 'scatac', 'mixed_per_method', 'atac-binary-images-01'),
    ('spatial-selection-02', 'spatial_rna', 'Python', 'tangram-full-images-01'),
    ('multiome-selection-02', 'rna_atac', 'Python', 'multiome-images-01'),
]
HELDOUT = [
    ('scpred', '1.9.2', 'R', 'scrna', 'cell_annotation/reference_transfer@2.0.0',
     'source-build-refresh-03/scpred/resolved/sources.json', STUDY/'scpred-original-references-02/report.json'),
    ('limma_voom', '3.62.2', 'R', 'bulk_rna', 'differential_expression/bulk_design_counts@1.0.0',
     'source-build-refresh-03/limma/resolved/sources.json', STUDY/'limmavoom-original-references-01/report.json'),
    ('pycistopic', '2.0a0', 'Python', 'scatac', 'dimensionality_reduction/atac_binary_embedding@1.0.0',
     'source-build-refresh-03/pycistopic/resolved/sources.json', SSD/'pycistopic-original-references-06/report.json'),
    ('macs3', '3.0.3', 'native_CLI_with_Python_package', 'bulk_atac', 'peak_calling/bulk_paired_alignment@2.0.0',
     'heldout-source-review-02/resolved/sources.json', SSD/'macs3-heldout-original-references-03/report.json'),
]


def collect(output):
    output.mkdir(parents=True, exist_ok=False)
    snapshots = output/'sources'; snapshots.mkdir()
    sources = []
    def capture(path):
        path = Path(path)
        payload = path.read_bytes()
        target = snapshots/f'{len(sources):03d}.json'; target.write_bytes(payload)
        sources.append(dict(source=str(path), snapshot=target.relative_to(output).as_posix(), sha256=sha256(target)))
        return json.loads(payload)
    rows = []
    for selection, domain, platform, environment in DEVELOPMENT:
        lock = capture(STUDY/selection/'lock.json')
        for method in lock['methods']:
            tool = method['tool_record']; original = tool.get('original_package', {})
            actual_platform = platform
            if platform == 'mixed_per_method':
                actual_platform = 'Python' if method['family'].lower() in ('pydeseq2', 'snapatac2') else 'R'
            rows.append(dict(family=method['family'], role='development', domain=domain,
                version=original.get('version', tool['version']), version_semantics='pinned_method_record_not_latest_release',
                platform=actual_platform, selected_device='CPU', gpu_requirement_claim='not_required_for_tested_workflow_only',
                interface=method['contract_id'], entrypoint=tool['original_entrypoint'],
                preparation=tool['origin'], compatibility_patch=original.get('compatibility_patch'),
                adapter_image_id=method['image_id'], native_base_image_id=None,
                image_folder=str(STUDY/environment), source=tool['source'],
                assets=tool.get('assets', []), selection=str(STUDY/selection/'lock.json'),
                full_profile_lifecycle='draft', current_automatic_attempts=[],
                evidence_boundary='Selection metadata; runtime and original-method receipts are separate evidence'))
    inventory = capture(STUDY/'heldout-environment-inventory-01/report.json')
    batch = capture(SSD/'heldout-batch-plan-04/batch.json')
    posthoc = capture(SSD/'posthoc-terminal-summary-01/report.json')
    for family, version, platform, domain, interface, source, native_report in HELDOUT:
        source_doc = capture(STUDY/source); native = capture(native_report)
        environment = next(r for r in inventory['runs'] if r['family'] == family)
        public_sources = [{k: s.get(k) for k in ('source_id', 'kind', 'original', 'commit', 'version')}
                          for s in source_doc['sources']]
        attempts = [{k: r.get(k) for k in ('arm', 'status', 'output', 'external_judge')}
                    for r in batch.get('attempts', []) if r['case'] == family]
        rows.append(dict(family=family, role='heldout_candidate', domain=domain, version=version,
            version_semantics='pinned_original_version_not_latest_release', platform=platform,
            selected_device='CPU', gpu_requirement_claim='selected_CPU_route_not_all_workflows',
            interface=interface, entrypoint='Documented target in frozen public goal; no prewritten project adapter',
            preparation='Developer-prepared native base; generated adapters judged separately', compatibility_patch=None,
            adapter_image_id=None, native_base_image_id=environment['image_id'], image_folder=None,
            source=public_sources, assets=[], selection='Four original families retained',
            native_reference_status=native['status'], native_reference_report=str(native_report),
            full_profile_lifecycle='draft', current_automatic_attempts=attempts,
            posthoc_diagnostic=[r for r in posthoc['methods'] if r['method']==family],
            evidence_boundary='Native base is not a generated analysis delivery; absence of attempts means not_run'))
    require(len(rows) == 12 and len({r['family'].lower() for r in rows}) == 12,
            'E_SELECTION', 'Expected eight development and four retained candidate families')
    fields = ['family', 'role', 'domain', 'version', 'version_semantics', 'platform', 'selected_device',
              'gpu_requirement_claim', 'interface', 'entrypoint', 'preparation', 'compatibility_patch',
              'adapter_image_id', 'native_base_image_id', 'image_folder', 'full_profile_lifecycle', 'evidence_boundary']
    with (output/'primary-methods.tsv').open('w', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter='\t', extrasaction='ignore')
        writer.writeheader(); writer.writerows(rows)
    record = dict(status='method_metadata_inventory_not_acceptance', captured_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__), methods=rows, source_snapshots=sources,
        primary_families=12, development_families=8, retained_candidates=4,
        supporting_scope='featureCounts/bedtools/samtools are additional chain tools; Scanpy application versions are separate demonstrations, not extra heldout families',
        no_new_scientific_fits=True, no_lifecycle_promotion=True,
        artifact_note='Folders identify original recorded exports, including incomplete histories; file existence is not runtime acceptance',
        table_sha256=sha256(output/'primary-methods.tsv'))
    write_json(output/'report.json', record)
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--label', required=True); a = p.parse_args()
    require(re.fullmatch('[A-Za-z0-9_-]{1,60}', a.label), 'E_PATH', 'Safe unique snapshot label required')
    print(collect(SSD/('publication-method-inventory-'+a.label)))

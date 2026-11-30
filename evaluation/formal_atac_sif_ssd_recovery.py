"""Repeat only the two interrupted full ATAC SIF cases on internal SSD."""
from pathlib import Path
import os
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import execute, freeze, verify_files
from evaluation.formal_extra_replay import references
from evaluation.formal_macs3_ssd_references import stage
from evaluation.experiment_storage import release
from evaluation.atac_compare import compare

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT / 'artifacts/formal-recovery-20261126'


def main():
    out = SSD / 'atac-sif-recovery-03'
    out.mkdir(exist_ok=False)
    record = dict(status='waiting_for_cgs_and_fragment_audit', runs=[], planned=2,
        driver_sha256=sha256(__file__), scientific_parameters_changed=False,
        original_fit_count_increment=0, new_dataset_count=0, direct_host_hpc='not_run')
    write_json(out / 'report.json', record)
    tick = time.monotonic()
    gates = [SSD / 'pycistopic-original-references-03/report.json', SSD / 'fragment-atac-content-audit-02/report.json']
    try:
        while not all(p.exists() and read_json(p)['status'] in ('passed', 'failed', 'incomplete', 'blocked') for p in gates):
            require(time.monotonic() - tick < 21600, 'E_UPSTREAM_TIMEOUT', 'Six-hour bounded queue expired')
            time.sleep(10)
        selection = STUDY / 'atac-extra-sif-selection-02'
        old = read_json(selection / 'lock.json'); verify_files(old['files'])
        image_source = Path(old['methods'][0]['sif'])
        images = out / 'images'; images.mkdir()
        record['sif_staging'] = stage(image_source, images / 'image.sif', old['methods'][0]['files'][str(image_source)])
        plan = read_json(selection / 'manifest.json'); protocol = read_json(selection / 'protocol.json')
        native, native_files = references('atac')
        copies = {}
        for method in old['methods']:
            key = (old['datasets'][0]['id'], method['id']); source = Path(native[key]['path']) / 'reference.tsv'
            dest = out / 'original-results' / method['id']; dest.mkdir(parents=True)
            require(sha256(source) == native[key]['sha256'], 'E_REFERENCE', 'Frozen original result changed')
            shutil.copyfile(source, dest / 'reference.tsv')
            require(sha256(dest / 'reference.tsv') == native[key]['sha256'], 'E_CHECKSUM', 'Reference copy differs')
            copies[key] = dest
        protocol.update(native_reference_files=native_files, driver_sha256=sha256(__file__),
            storage_recovery='Same complete data, request, image and tolerance; SIF and active job mounts are on E internal SSD')
        write_json(out / 'protocol.json', protocol)
        plan.update(study_id='atac_full_sif_internal_ssd_recovery_03', protocol=str(out / 'protocol.json'))
        for method in plan['methods']: method['sif'] = str(images / 'image.sif')
        write_json(out / 'manifest.json', plan); freeze(out / 'manifest.json', out / 'lock.json')
        jobs = out / 'runtime-jobs'; os.environ['BIOPACK_JOB_ROOT'] = str(jobs)
        record['status'] = 'running'; write_json(out / 'report.json', record)
        execute(out / 'lock.json', out / 'analysis')
        for actual in read_json(out / 'analysis/report.json')['runs']:
            row = dict(dataset=actual['dataset'], method=actual['method'], output=actual['output'], status='not_run')
            try:
                require(actual['status'] == 'passed', 'E_EXECUTION', 'Native SIF analysis did not pass')
                key = (actual['dataset'], actual['method'])
                row.update(comparison=compare(actual['output'], copies[key]), status='passed',
                    independent_reference=native[key], reference_copy=str(copies[key]))
            except Exception as exc:
                row.update(status='failed', code=getattr(exc, 'code', 'E_FIDELITY'), error=str(exc))
            record['runs'].append(row); write_json(out / 'report.json', record)
        record['input_copy_release'] = []
        for job in sorted(jobs.iterdir()):
            try: record['input_copy_release'].append(release(jobs, job, old['datasets'][0]['request']))
            except Exception as exc: record['input_copy_release'].append(dict(status='blocked_copy_retained', error=str(exc)))
        record['status'] = 'passed' if all(r['status'] == 'passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_RECOVERY'), error=str(exc))
    write_json(out / 'report.json', record)
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()

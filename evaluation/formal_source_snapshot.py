"""Export a source/wheel checkpoint; scientific acceptance remains separate."""
import argparse
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def snapshot(output):
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    report=dict(status='preparing_source_checkpoint',started_utc=datetime.now(timezone.utc).isoformat(),
                scientific_fits=0,publication_complete=False,driver_sha256=sha256(__file__))
    write_json(output/'checkpoint.json',report)
    try:
        script=ROOT/'scripts/make-release.py'
        spec=importlib.util.spec_from_file_location('source_release',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        receipt=module.build_release(ROOT,output)
        folder=output/'BioPack-0.8.0';manifest=read_json(folder/'release-manifest.json')
        archive=output/receipt['source_archive']
        with zipfile.ZipFile(archive) as package:
            require(package.testzip() is None,'E_CHECKSUM','Source archive CRC failure')
            names=package.namelist()
            require(len(names)==len(set(names)),'E_DUPLICATE','Duplicate archive member')
            for row in manifest['files']:
                copy=folder/row['path']
                require(sha256(copy)==row['sha256'],'E_CHECKSUM','Source copy changed')
                require(sha256(ROOT/row['path'])==row['sha256'],'E_SOURCE_CHANGED','Source changed during checkpoint; preserve and rerun in a new directory')
                require(package.read('BioPack-0.8.0/'+row['path'])==copy.read_bytes(),'E_CHECKSUM','Archive/source bytes differ')
        wheel=ROOT/'artifacts/formal-recovery-20261126/bulk-atac-wheel-check-01/dist/biopack_rna_atac-0.8.0-py3-none-any.whl'
        expected='ce42f58fd64f5912e34dbb0fbbb14e37e8950c887c1dbf8f10d1454a6c854fa6'
        require(sha256(wheel)==expected,'E_CHECKSUM','Previously checked wheel changed')
        shutil.copyfile(wheel,output/wheel.name)
        require(sha256(output/wheel.name)==expected,'E_CHECKSUM','Wheel copy mismatch')
        report.update(status='passed_source_archive_integrity_only',source_archive=receipt,
                      wheel=dict(path=wheel.name,sha256=expected,bytes=wheel.stat().st_size,
                                 validation='Reuses prior independent wheel installation; no new installation claimed'),
                      copied_files=len(manifest['files']),release_builder_sha256=sha256(script),
                      excluded='Controller state, task databases, connection tokens, virtual environments and linked directories; filename/path policy, not a full-content credential audit',
                      limitations=['Not the final study release; ongoing results/docs will need a new snapshot',
                                   'Method images, complete study data and external experiment artifacts are delivered separately',
                                   'Included historical acceptance records retain their original dates and scope'])
        text=('BioPack source checkpoint\n\nThis archive records source and documentation while full-data experiments are still running. '
              'It is not the final study release or a claim that all methods passed. Install the copied wheel using its documented extras, '
              'or follow BioPack-0.8.0/docs/engineering-release.md. Images and full datasets are separate. '
              'The wheel reuses the previously tested 0.8.0 controller; release-packaging/reporting changes are in the source snapshot.\n')
        (output/'CHECKPOINT-README.txt').write_text(text,encoding='utf8')
    except Exception as exc:
        report.update(status='failed_checkpoint',code=getattr(exc,'code','E_CHECKPOINT'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(output/'checkpoint.json',report)
    files=[p for p in output.iterdir() if p.is_file() and p.name!='checksums.json']
    write_json(output/'checksums.json',{'files':[dict(path=p.name,sha256=sha256(p),bytes=p.stat().st_size) for p in sorted(files)]})
    print(json.dumps(report,ensure_ascii=False),flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args()
    result=snapshot(args.output)
    sys.exit(0 if result['status']=='passed_source_archive_integrity_only' else 1)

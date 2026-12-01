"""Versioned public support fix; preserve packet 01 and all frozen case bytes."""
from pathlib import Path
import os
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    source=Path('D:/BioPack/human-linux-20261129-01');dest=Path('D:/BioPack/human-linux-20261129-02')
    dest.mkdir(exist_ok=False);files=read_json(source/'checksums.json')
    changed={'workbench.py','START-HERE.md','packet.json'}
    for name in files:
        if name in changed:continue
        target=dest/name;target.parent.mkdir(parents=True,exist_ok=True)
        os.link(source/name,target)
    shutil.copyfile(ROOT/'evaluation/human_linux_workbench.py',dest/'workbench.py')
    shutil.copyfile(ROOT/'docs/human-linux-step-by-step.md',dest/'START-HERE.md')
    packet=read_json(source/'packet.json')
    packet.update(version='1.0.1',previous_packet_checksum_sha256=sha256(source/'checksums.json'),
        change='Interrupted export without a checksum receipt submits incomplete; no missing-file crash. Public inputs, runtime, bases, binding and budgets unchanged.',
        storage='Unchanged local files are same-volume hardlinks to packet 01, not independent backups; copy whole folder to target Linux.',
        target_adapter_supplied=False,original_method_source_supplied=True)
    write_json(dest/'packet.json',packet)
    for name in changed:files[name]=sha256(dest/name)
    write_json(dest/'checksums.json',files)
    out=ROOT/'artifacts/gpb-next-stage-20261129/human-packet-02';out.mkdir(exist_ok=False)
    report=dict(status='checking',directory=str(dest),human_measurements='not_run',external_clean_linux='not_run')
    write_json(out/'report.json',report)
    try:
        for name,h in files.items():require(sha256(dest/name)==h,'E_CHECKSUM','Public copy differs: '+name)
        report.update(status='passed_public_handoff_checks',files=len(files),bytes=sum((dest/name).stat().st_size for name in files),
            checksum_index_sha256=sha256(dest/'checksums.json'),target_adapter_supplied=False,original_method_source_supplied=True,
            public_runtime_changed=False,source_versions_changed=False,driver_sha256=sha256(__file__))
    except Exception as exc:report.update(status='failed',error=str(exc))
    write_json(out/'report.json',report);print(report['status'])


if __name__=='__main__':main()

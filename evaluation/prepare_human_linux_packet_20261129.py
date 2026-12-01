"""Prepare public Linux materials, without recording a human attempt."""
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125')
    out=Path('D:/BioPack/human-linux-20261129-01');out.mkdir(exist_ok=False)
    evidence=ROOT/'artifacts/gpb-next-stage-20261129/human-packet-01';evidence.mkdir(exist_ok=False)
    record=dict(status='preparing',human_measurements='not_run',external_linux_execution='not_run',files=0)
    write_json(evidence/'report.json',record)
    try:
        common=study/'human-public-runtime-01'
        manifest=read_json(common/'manifest.json')
        for name,item in manifest['common_source_files'].items():require(sha256(common/'runtime'/name)==item['sha256'],'E_CHECKSUM','Public runtime changed')
        shutil.copytree(common,out/'common',ignore=shutil.ignore_patterns('public-runtime.zip'))
        (out/'cases').mkdir();(out/'bound').mkdir();(out/'support').mkdir()
        for case in ('scpred','limma_voom','macs3'):
            binding=study/'human-casepacks-bound-01'/(case+'.json');bound=read_json(binding)
            source=Path(bound['public_case_manifest']['path']);require(sha256(source)==bound['public_case_manifest']['sha256'],'E_CHECKSUM','Bound case changed')
            m=read_json(source);target=out/'cases'/case;target.mkdir()
            for name,h in m['files'].items():
                original=(source.parent/name).resolve();require(original.is_relative_to(source.parent.resolve()),'E_PATH','Public path escape')
                require(sha256(original)==h,'E_CHECKSUM','Public case changed: '+name)
                dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(original,dst)
            shutil.copyfile(source,target/'manifest.json');shutil.copyfile(binding,out/'bound'/(case+'.json'))
        env=study/'human-environments-02';index=read_json(env/'index.json')
        (out/'environments').mkdir();shutil.copyfile(env/'index.json',out/'environments/index.json')
        for image in index['images']:
            src=env/image['folder']/image['archive']['path'];require(sha256(src)==image['archive']['sha256'],'E_CHECKSUM','Shared base changed')
            dest=out/'environments'/image['folder']/src.name;dest.parent.mkdir();shutil.copyfile(src,dest)
        shutil.copyfile(ROOT/'evaluation/human_linux_workbench.py',out/'workbench.py')
        # The original recorder is copied unchanged, not simulated or started.
        logger=out/'cases/scpred/human_baseline_log.py';shutil.copyfile(logger,out/'human_baseline_log.py')
        shutil.copyfile(logger,out/'support/human_baseline_log.py')
        # Extract ONLY the frozen public transport functions, with exact AST text.
        code=(common/'runtime/biopack/execution.py').read_text(encoding='utf8');tree=ast.parse(code)
        names=('runtime_command','helper_command')
        bodies=[ast.get_source_segment(code,n) for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        require(len(bodies)==2,'E_PACKET','Frozen runtime functions missing')
        transport='import json, os, uuid\nfrom pathlib import Path\ndef require(condition, code, message):\n    if not condition: raise ValueError(code+": "+message)\n\n'+'\n\n'.join(bodies)+'\n'
        (out/'support/public_transport.py').write_text(transport,encoding='utf8')
        shutil.copyfile(ROOT/'docs/human-linux-step-by-step.md',out/'START-HERE.md')
        # This is a declaration supplied in conversation, not operator identity or timed activity.
        write_json(out/'prior-exposure-declaration.json',dict(source='user_response_in_project_conversation',
            machine='Another clean Linux machine or VM',exposure='Saw results only; did not read adapters or specific installation repairs',
            interpretation='Outcome-exposed, not code-exposed by self-report; not a fully blinded or naive operator',
            operator_id=None,confirmed_by_operator_on_target=None,human_activity_started=False))
        roles={r:i['image_id'] for i in index['images'] for r in i['roles']}
        write_json(out/'packet.json',dict(version='1.0.0',status='prepared_for_user_not_started',
            automatic_lock_sha256=index['automatic_lock_sha256'],cases=['scpred','limma_voom','macs3'],
            sif_builder_image=roles['sif_builder_image'],singularity_helper=roles['singularity_helper'],
            public_runtime_manifest_sha256=sha256(common/'manifest.json'),
            transport_origin_sha256=sha256(common/'runtime/biopack/execution.py'),
            helper_scope='Only infrastructure, unchanged public transport and blank adapter scaffold; no scientific answer or hidden evaluator',
            measurements='not_run',controller_release='Frozen public runtime, not rc4',
            limits='Supplemental infrastructure assistance is disclosed; no claim of independent cold installation or direct-host SIF validation'))
        files={p.relative_to(out).as_posix():sha256(p) for p in out.rglob('*') if p.is_file()}
        write_json(out/'checksums.json',files)
        for name,h in files.items():require(sha256(out/name)==h,'E_CHECKSUM','Delivered copy differs')
        # Root checksums also cover all original public manifests and binding records.
        record.update(status='passed_public_packet_preparation',directory=str(out),files=len(files),
            bytes=sum((out/name).stat().st_size for name in files),checksum_index_sha256=sha256(out/'checksums.json'),
            independent_human_analysis='not_run',scientific_code_supplied=False,driver_sha256=sha256(__file__))
    except Exception as exc:record.update(status='failed',error=str(exc),code=getattr(exc,'code','E_PACKET'))
    write_json(evidence/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()

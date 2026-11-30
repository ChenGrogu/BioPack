"""Prospective whole-data application runs through the production packager."""
import argparse
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.packaging.controller import package


def main(case):
    study=Path('D:/BioPack/formal-study-20261125');selection=study/'application-full-selection-01'
    protocol=read_json(selection/'protocol.json');verify_files(protocol['files'])
    out=study/f'application-full-{case}-01'
    require(not out.exists(),'E_OUTPUT_EXISTS','Keep previous trials')
    receipt=study/f'application-full-{case}-01.execution.json'
    require(not receipt.exists(),'E_OUTPUT_EXISTS','Keep previous receipts')
    base=protocol['base_image_id'];tag='biopack/formal-application-base:c080cf59db52b4b9'
    os.environ['BIOPACK_BUNDLE_REGISTRY']=str(selection/'empty-operator-registry.json')
    os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(selection/'empty-environment-registry.json')
    for name,data in [('empty-operator-registry.json',{'tools':[]}),('empty-environment-registry.json',{'images':[]})]:
        p=selection/name
        if not p.exists():write_json(p,data)
    row=dict(status='running',case=case,protocol_sha256=sha256(selection/'protocol.json'),
        script_sha256=sha256(__file__),public_output_document_sha256=sha256(ROOT/'docs/output-semantics.md'),
        original_reference_files={str(p):sha256(p) for p in (selection/'reference').iterdir()},
        whole_paper_reproduction=False,formal_heldout=False,independent_fidelity='not_run',human_adapter_edits=[])
    write_json(receipt,row);start=time.monotonic()
    try:
        with process.runtime_session():
            import json
            info=json.loads(process.check_output(['docker','image','inspect',base],text=True,timeout=60))[0]
            require(info['Id']==base,'E_IMAGE','Base changed');process.run(['docker','tag',base,tag],check=True,timeout=60)
            state=package(selection/(case+'-sources.yaml'),out,config_file=selection/'config.yaml')
        row.update(status=state['status'],packaging_state_sha256=sha256(out/'state.json'))
    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_APPLICATION'),error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(receipt,row);print(row,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('case',choices=['analysis','wet_dry']);a=p.parse_args();main(a.case)

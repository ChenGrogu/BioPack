"""Freeze a new development attempt after narrowly recorded controller changes.

This does not re-sign the old result. Old input bytes, interfaces, validators,
method images and independent native references must remain unchanged.
"""
import argparse
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import freeze,verify_files

ALLOWED={str(ROOT/'biopack/packaging/sources.py'):'Capture original R build metadata omitted by previous allowlist',
         str(ROOT/'biopack/packaging/generator.py'):'Document existing adapter input bindings and require(condition,code,message); no scientific API/validator change'}


def successor(selection,destination,datasets=None,methods=None):
    selection=Path(selection);destination=Path(destination);old=read_json(selection/'lock.json');changes=[]
    for name,expected in old['files'].items():
        p=Path(name);require(p.is_file(),'E_FROZEN','Missing original frozen file: '+name);actual=sha256(p)
        if actual!=expected:
            require(name in ALLOWED,'E_FROZEN','Unapproved change to frozen scientific material: '+name)
            snapshot=Path('D:/BioPack/formal-study-20261125/controller-development-snapshot-03')/p.relative_to(ROOT)
            require(snapshot.is_file() and sha256(snapshot)==expected,'E_FROZEN','Original controller bytes were not preserved')
            changes.append(dict(path=name,previous_sha256=expected,current_sha256=actual,reason=ALLOWED[name],original_snapshot=str(snapshot)))
    destination.mkdir(exist_ok=False);plan=read_json(selection/'manifest.json');proto=read_json(selection/'protocol.json')
    verify_files(proto.get('reference_files',{}))
    if (selection/'reference').is_dir():
        shutil.copytree(selection/'reference',destination/'reference')
        proto['reference_files']={str(p):sha256(p) for p in (destination/'reference').rglob('*') if p.is_file()}
    proto['development_transition']=dict(previous_lock=str(selection/'lock.json'),previous_lock_sha256=sha256(selection/'lock.json'),controller_changes=changes,
        previous_results_preserved=True,scientific_parameters_changed=False,interfaces_validators_changed=False,request_bytes_changed=False,images_changed=False,
        human_intervention='Explicit developer retry after WSL swap I/O errors and packaging-controller development; not fully automatic heldout evidence')
    write_json(destination/'protocol.json',proto);plan.update(study_id=plan['study_id']+'_recovery_dev03',protocol=str(destination/'protocol.json'))
    if datasets:plan['datasets']=[d for d in plan['datasets'] if d['id'] in datasets]
    if methods:plan['methods']=[m for m in plan['methods'] if m['id'] in methods]
    write_json(destination/'manifest.json',plan);result=freeze(destination/'manifest.json',destination/'lock.json')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--selection',required=True);p.add_argument('--output',required=True);p.add_argument('--dataset',action='append');p.add_argument('--method',action='append');a=p.parse_args()
    print(successor(a.selection,a.output,a.dataset,a.method),flush=True)

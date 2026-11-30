"""Preserve frozen project sources independently of future workspace edits.

This is a source-only archive. Dataset/image receipts remain in their original
experiment records; controller state, operator settings and credentials are not
selected.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require


SOURCE_ROOTS={'biopack','runtimes','task_specs','data_types','protocol','extensions','evaluation'}


def selected_source(path, workspace):
    path=Path(path);workspace=Path(workspace).resolve()
    if path.is_symlink() or not path.resolve().is_relative_to(workspace):return False
    relative=path.resolve().relative_to(workspace)
    if '__pycache__' in relative.parts or 'node_modules' in relative.parts:return False
    if relative.parts[0] in SOURCE_ROOTS and path.suffix in ('.py','.R','.json','.yaml'):
        return True
    # Explicitly frozen independent reference/observer scripts, not copied
    # packages, arbitrary artifact metadata, inputs, caches or controller state.
    return (relative.parts[0]=='artifacts' and path.parent.name in ('code','reference')
            and path.suffix in ('.py','.R'))


def archive(protocols, output, workspace=ROOT):
    workspace=Path(workspace).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Preserve prior source archives')
    chosen={};bindings=[]
    for name in protocols:
        path=Path(name).resolve();document=read_json(path)
        require(isinstance(document.get('files'),dict),'E_PROTOCOL','Expected frozen file map')
        rows=[]
        for source,expected in document['files'].items():
            if not selected_source(source,workspace):continue
            original=Path(source).resolve()
            require(sha256(original)==expected,'E_FROZEN','Selected source differs from frozen evidence')
            relative=original.relative_to(workspace).as_posix()
            require(relative not in chosen or chosen[relative]['sha256']==expected,'E_CONFLICT','Two frozen source versions need separate archives')
            chosen[relative]=dict(original_path=source,sha256=expected)
            rows.append(relative)
        bindings.append(dict(protocol=str(path),sha256=sha256(path),selected_sources=rows,
                             excluded_file_entries=len(document['files'])-len(rows)))
    require(chosen,'E_EMPTY','No frozen project source selected')
    output.mkdir(parents=True,exist_ok=False)
    for relative,item in chosen.items():
        target=output/'sources'/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(item['original_path'],target)
        require(sha256(target)==item['sha256'],'E_CHECKSUM','Archived source differs')
        item['archive_path']=target.relative_to(output).as_posix()
        item['bytes']=target.stat().st_size
    report=dict(status='passed_source_only_archive',created_utc=datetime.now(timezone.utc).isoformat(),
        source_files=len(chosen),source_bytes=sum(r['bytes'] for r in chosen.values()),
        files=chosen,bindings=bindings,controller_version='0.8.1 unchanged',
        scientific_runs=0,new_images=0,
        scope='Only exact frozen project/reference sources. Not a complete dataset, image, environment or portable experiment archive.',
        verification='Resolve each archive_path under this directory and compare SHA256; original paths record historical locations only.')
    write_json(output/'index.json',report)
    return report


def verify(output):
    root=Path(output).resolve();report=read_json(root/'index.json')
    for item in report['files'].values():
        target=(root/item['archive_path']).resolve()
        require(target.is_relative_to(root) and sha256(target)==item['sha256'],'E_CHECKSUM','Frozen source snapshot changed or escaped archive')
    return dict(status='passed',files=len(report['files']),index_sha256=sha256(root/'index.json'))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--protocol',action='append',required=True)
    parser.add_argument('--output',required=True);args=parser.parse_args()
    archive(args.protocol,args.output);print(verify(args.output))

"""Archive the verified example bank; never include developer environments."""
import argparse
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require


def main(bank,output):
    bank=Path(bank).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Keep previous archives')
    manifest=read_json(bank/'manifest.json');verification=read_json(bank/'installed-wheel-verification-01.json')
    require(verification['status']=='passed_portable_example_checks' and verification['manifest_sha256']==sha256(bank/'manifest.json'),
        'E_UPSTREAM','Example verification missing or changed')
    files={**manifest['files'],'manifest.json':sha256(bank/'manifest.json'),
        'installed-wheel-verification-01.json':sha256(bank/'installed-wheel-verification-01.json')}
    for name,digest in files.items():
        source=(bank/name).resolve()
        require(source.is_relative_to(bank) and not source.is_symlink() and sha256(source)==digest,
            'E_CHECKSUM','Source payload changed or escaped')
        require(not {'work','cache','.venv','__pycache__'}.intersection(Path(name).parts)
            and source.name not in ('connection.json','.env','auth.json','credentials.json'),
            'E_EXPORT','Private control state is not an example payload')
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for name in sorted(files):archive.write(bank/name,name)
    import hashlib
    with zipfile.ZipFile(output) as archive:
        require(set(archive.namelist())==set(files),'E_ARCHIVE','Archive contents differ')
        for name,digest in files.items():
            h=hashlib.sha256()
            with archive.open(name) as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
            require(h.hexdigest()==digest,'E_CHECKSUM','Archived payload differs: '+name)
    receipt=dict(status='passed_example_archive',archive=str(output),bytes=output.stat().st_size,sha256=sha256(output),
        payload_files=len(files),bank=str(bank),checks_passed=verification['passed'],new_scientific_fits=0,
        new_runtime_analyses=0,new_original_method_comparisons=0,profile_promotion=False)
    write_json(output.with_suffix('.receipt.json'),receipt);print(receipt,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--bank',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();main(args.bank,args.output)

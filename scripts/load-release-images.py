"""Load checksum-verified release images through the configured runtime backend."""
import argparse
import json
from pathlib import Path
from biopack import process
from biopack.common import sha256,require


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--index',required=True)
    args=parser.parse_args();index=Path(args.index).resolve()
    rows=json.loads(index.read_text(encoding='utf-8'))['images']
    with process.runtime_session():
        for item in rows:
            archive=(index.parent/item['archive']).resolve()
            require(archive.is_relative_to(index.parent),'E_PATH','Image archive outside delivery folder')
            require(archive.is_file() and sha256(archive)==item['archive_sha256'],'E_CHECKSUM','Image archive mismatch: '+archive.name)
            if process.run(['docker','image','inspect',item['image_id']],capture_output=True,timeout=60).returncode:
                process.run(['docker','load','-i',str(archive)],check=True,timeout=900)
            actual=json.loads(process.check_output(['docker','image','inspect',item['image_id']],text=True,timeout=60))[0]['Id']
            require(actual==item['image_id'],'E_CHECKSUM','Restored Docker image identity differs')
            if item.get('tag'):process.run(['docker','tag',actual,item['tag']],check=True,timeout=60)
            print(json.dumps({'status':'passed','image_id':actual,'tag':item.get('tag')}))


if __name__=='__main__':main()

"""Isolated development service; never uses or modifies the operator's job DB."""
import argparse
import os
from pathlib import Path
from biopack.common import write_json

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',required=True);parser.add_argument('--port',type=int,default=8770)
    parser.add_argument('--bundle',action='append',default=[])
    args=parser.parse_args();root=Path(args.root).resolve();root.mkdir(parents=True,exist_ok=True)
    os.environ['BIOPACK_BUNDLE_REGISTRY']=str(root/'bundles.json')
    os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(root/'environments.sqlite3')
    from biopack.registry import register_bundle
    for bundle in args.bundle:register_bundle(bundle)
    config=root/'config.yaml'
    if not config.exists():
        config.write_text('model:\n  provider: codex\n  model: gpt-6-astra\n  max_calls: null\n  timeout_seconds: 180\n  max_prompt_chars: 350000\nmax_repairs: 2\nbuild_timeout_seconds: 900\nbase_image: biopack/core:0.1.0\nexport: true\nsif_builder_image: biopack/sif-builder:1.5.5\n',encoding='utf-8')
    from biopack.web.server import serve
    return serve(['--port',str(args.port),'--state-dir',str(root/'state'),'--config',str(config),'--connection-file',str(root/'connection.json')])

if __name__=='__main__':main()

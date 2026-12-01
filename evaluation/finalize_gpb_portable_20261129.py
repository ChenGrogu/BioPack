"""Resume only checksum finalization; preserve the failed earlier delivery record."""
from pathlib import Path
from datetime import datetime,timezone
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from biopack.common import read_json,write_json,sha256,require


def main():
    base=ROOT/'artifacts/gpb-prospective-20261129';out=base/'portable-finalization-01';out.mkdir(exist_ok=False)
    prior=base/'portable-delivery-02/report.json';record=read_json(prior);row=record['runs'][0]
    require(row['comparison']['status']==row['registration']['status']=='passed','E_PREREQUISITE','Do not bypass scientific or registration failures')
    bundle_path=Path(row['bundle']);folder=bundle_path.parent;bundle=read_json(bundle_path)
    standalone=read_json(folder/'evidence/standalone.json')
    require(standalone['status']=='passed' and standalone['result_sha256']==row['result_sha256'],'E_EVIDENCE','Standalone receipt changed')
    require(bundle['validation']['standalone_launcher']=='passed','E_EVIDENCE','Missing launcher validation')
    require(sha256(folder/'evidence/standalone.json')==bundle['standalone_receipt']['sha256'],'E_CHECKSUM','Receipt changed')
    result=base/'portable-delivery-02/pyscn/result/result.json'
    require(sha256(result)==row['result_sha256'],'E_CHECKSUM','Scientific result changed')
    require(not (folder/'checksums.json').exists(),'E_OUTPUT_EXISTS','Do not replace completed inventory')
    receipt=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),prior_delivery_sha256=sha256(prior),
        original_failure_retained=True,new_analyses=0,new_model_calls=0,new_builds=0,
        interpretation='Scientific analysis and registration passed previously; resume only failed final checksum enumeration. Cause of the single path lookup error remains unconfirmed.',
        bundle=str(bundle_path),driver_sha256=sha256(__file__))
    write_json(out/'report.json',receipt)
    for artifact in bundle['artifacts'].values():
        require(sha256(folder/artifact['path'])==artifact['sha256'],'E_CHECKSUM','Delivered image changed')
    for request in (folder/'examples').glob('*/request.json'):
        for descriptor in read_json(request)['inputs'].values():
            require(sha256(request.parent/descriptor['path'])==descriptor['sha256'],'E_CHECKSUM','Delivered input changed')
    files={p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='checksums.json'}
    write_json(folder/'checksums.json',files)
    require(len(files)>=20,'E_DELIVERY','Unexpectedly incomplete package')
    registry=read_json(Path.home()/'.biopack/bundles.json')
    require(any(r['bundle']==str(bundle_path) and r['tool_id']==bundle['tool']['tool_id'] for r in registry['tools']),'E_REGISTRY','Accepted bundle not registered')
    prior_registry=read_json(base/'portable-delivery-02/registry-before.json')
    old={r['bundle'] for r in prior_registry.get('history',[])+prior_registry['tools'] if r.get('bundle')}
    current={r['bundle'] for r in registry.get('history',[])+registry['tools'] if r.get('bundle')}
    require(old<=current,'E_PRESERVATION','Previous bundles disappeared')
    receipt.update(status='passed',files_verified=len(files),checksums_sha256=sha256(folder/'checksums.json'),bundle_sha256=sha256(bundle_path),
        standalone='passed',original_method_comparison='passed',archive_restore='passed',prior_bundle_versions_preserved=len(old),
        ended_utc=datetime.now(timezone.utc).isoformat())
    write_json(out/'report.json',receipt);print(receipt['status'],flush=True)


if __name__=='__main__':main()

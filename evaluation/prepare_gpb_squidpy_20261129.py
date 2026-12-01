"""Freeze complete public spatial sections and the native comparison before generation."""
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import sys
import urllib.request
import anndata as ad
import numpy as np
import pandas as pd
import yaml

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'.development/gpb-0.8.4rc6'
sys.path.insert(0,str(CANDIDATE));os.environ['BIOPACK_ROOT']=str(CANDIDATE)
from biopack.common import sha256, write_json
from biopack.validation import validate_inputs


def main():
    case=ROOT/'artifacts/gpb-capability-execution-20261129/squidpy-selection-01';case.mkdir(exist_ok=False)
    data=Path('D:/BioPack/gpb-capability-study-20261129/squidpy-data-01')
    inputs=Path('D:/BioPack/gpb-capability-study-20261129/squidpy-inputs-01');inputs.mkdir(exist_ok=False)
    downloads=json.loads((data/'downloads.json').read_text())
    cid='spatial_neighborhood_enrichment/grid_label_permutation@1.0.0';requests=[];records=[]
    schema=json.loads((CANDIDATE/'data_types/spatial_coordinates.schema.json').read_text())
    for row in downloads['datasets']:
        path=Path(row['path']);assert sha256(path)==row['sha256']
        source=ad.read_h5ad(path)
        folder=inputs/row['id'];folder.mkdir()
        d={k:v['const'] for k,v in schema['properties'].items() if 'const' in v}
        library=list(source.uns['spatial']);assert len(library)==1
        d.update(path='locations.h5ad',species='Mus musculus',coordinate_system='full_resolution_image_xy',source_id=row['url'],label_source='Squidpy official prepared section obs.cluster; supplied region labels, not new inference')
        obs=source.obs[['cluster','array_row','array_col']].copy();obs['sample_id']=library[0]
        a=ad.AnnData(np.asarray(source.obsm['spatial'],dtype=np.float64).copy(),obs=obs,var=pd.DataFrame(index=['x','y']))
        a.uns['biopack']={k:v for k,v in d.items() if k not in ('path','format','layer')}
        a.write_h5ad(folder/d['path']);d['sha256']=sha256(folder/d['path'])
        req=dict(protocol_version='1.0.0',contract_id=cid,inputs={'locations':d},parameters=dict(cluster_key='cluster',n_neighbors=6,n_rings=1,n_perms=1000),execution=dict(seed=17,cpus=4,memory_mb=16384,timeout_seconds=1800,network=False))
        write_json(folder/'request.json',req);validate_inputs(req,folder);requests.append(str(folder/'request.json'))
        assert list(a.obs_names)==list(source.obs_names) and np.array_equal(a.X,source.obsm['spatial'])
        records.append(dict(id=row['id'],source=str(path),source_sha256=row['sha256'],locations=a.n_obs,labels=int(a.obs.cluster.nunique()),coordinate_sha256=d['sha256'],expression_used=False,conversion='Copy all original location IDs, measured obsm.spatial and supplied labels without fitting, filtering, normalization or rescaling.',request=requests[-1]))
    url='https://api.github.com/repos/scverse/squidpy/git/ref/tags/v1.6.5'
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'BioPack'}),timeout=45) as r:tag=json.load(r)
    write_json(case/'tag.json',tag);commit=tag['object']['sha']
    if tag['object']['type']=='tag':
        with urllib.request.urlopen(urllib.request.Request(tag['object']['url'],headers={'User-Agent':'BioPack'}),timeout=45) as r:tag=json.load(r)
        write_json(case/'annotated-tag.json',tag);commit=tag['object']['sha']
    goal='''Package one mainstream Squidpy 1.6.5 spatial-neighborhood workflow using the supplied grid_label_permutation interface. Full real Visium tissue sections are supplied as coordinate-only h5ad objects: X contains measured x/y full-resolution image pixels, not gene expression; obs contains sample_id and original published cluster labels. Preserve all locations. Read parameters and seed from the request. No expression normalization, new labels, image segmentation or arbitrary subsampling.
Call original sq.gr.spatial_neighbors with spatial_key="spatial", coord_type="grid", n_neighs=n_neighbors, n_rings=n_rings, transform=None, set_diag=False, key_added="spatial", copying the declared coordinate X to obsm.spatial. Sort provided label categories lexicographically before calling sq.gr.nhood_enrichment(cluster_key=cluster_key,n_perms=n_perms,numba_parallel=False,seed=execution.seed,n_jobs=1,backend="loky",show_progress_bar=False). One BLAS/Numba worker; execution.cpus is a cap, not an equality constraint.
Core enrichment.tsv must retain native count and native zscore for every lexicographic source_label,target_label pair, including same-label pairs. Native nonfinite zscores caused by zero permutation variance must be empty/null with test_status=zero_null_variance; other scores use tested. Never invent p-values or replace the original algorithm. Supplementary graph.h5ad is required: X is the original sparse spatial_connectivities, both axes exactly the original location ID order, obsm.spatial unchanged, and original spatial_distances in obsp.spatial_distances. Same method, one capability and one image. Run offline and as an unprivileged user; installed scientific packages must remain available when /work is mounted. Use original package APIs, not rewritten neighbor/permutation algorithms. Version 1.6.5 is a fixed supported release, not a latest-version claim.'''
    manifest=dict(sources=[dict(id='squidpy_165',kind='repository',url='https://github.com/scverse/squidpy',revision=commit)],goal=goal,target=dict(os='linux',architecture='amd64',device='cpu',offline=True),follow_paper_repositories=False,validation_requests={cid:requests})
    (case/'sources.yaml').write_text(yaml.safe_dump(manifest,sort_keys=False),encoding='utf-8')
    cfg=yaml.safe_load((ROOT/'artifacts/gpb-capability-execution-20261129/scanpy-selection-02/config.yaml').read_text())
    cfg.update(interfaces=dict(version='1.0.0',mode='defaults',contracts=[],preferred_contracts=[cid]),base_image='biopack/capability-core:c080cf59',python_environment='isolated')
    (case/'config.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False),encoding='utf-8')
    write_json(case/'interfaces.json',cfg['interfaces']);write_json(case/'inputs.json',records)
    files={}
    for name in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (CANDIDATE/name).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.R','.json','.yaml','.yml') and '__pycache__' not in p.parts:files[str(p)]=sha256(p)
    extra=[Path(__file__),ROOT/'evaluation/gpb_capability_squidpy_reference.py',ROOT/'evaluation/gpb_capability_squidpy_compare.py',ROOT/'evaluation/run_gpb_capability_squidpy_20261129.py',ROOT/'evaluation/budget_model.py',ROOT/'artifacts/gpb-prospective-20261129/selection-01/manifest.json',ROOT/'artifacts/gpb-capability-execution-20261129/cohort.json',CANDIDATE/'docs/output-semantics.md',*inputs.rglob('*'),*case.rglob('*')]
    for p in extra:
        if p.is_file():files[str(p)]=sha256(p)
    write_json(case/'lock.json',dict(status='frozen_before_generation',created_utc=datetime.now(timezone.utc).isoformat(),controller=str(CANDIDATE),files=files,family='Squidpy',version='1.6.5',commit=commit,contract_id=cid,requests=requests,selection='Selected before execution; source/API qualification and new reviewed coordinate interface prepared by developer, no manually supplied adapter',comparator=dict(graph='exact',coordinate_identity='exact',pair_counts='exact',zscore_rtol=1e-7,zscore_atol=1e-8),runtimes=['docker','singularity_helper'],human_adapter_edits_allowed=False))
    print(json.dumps(dict(status='prepared_and_frozen',locations=[r['locations'] for r in records],commit=commit)))


if __name__=='__main__':main()

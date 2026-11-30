"""Create single-fault diagnostic inputs from whole real datasets, in a container.

These deliberately invalid objects are never biological benchmark observations.
The fixed source files are read-only; modified copies get new checksums.
"""
import copy
import hashlib
import json
from pathlib import Path
import sys
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(1048576):h.update(b)
    return h.hexdigest()


def main(plan_file):
    plan=json.loads(plan_file.read_text());root=plan_file.parent;rows=[]
    for case in plan['cases']:
        folder=root/case['id'];folder.mkdir(exist_ok=False)
        req=copy.deepcopy(case['request']);neg=copy.deepcopy(req);kind=case['mutation'];role=case['role']
        d=neg['inputs'][role];src=(folder/d['path']).resolve();before=sha(src)
        assert before==d['sha256'],'Source changed before mutation'
        if kind=='contrast_unobserved':neg['parameters']['contrast']['numerator']='not_a_measured_condition'
        elif kind=='asset_checksum':d['sha256']='0'*64
        else:
            dst=folder/('negative_'+role+src.suffix)
            if d['format']=='h5ad':
                a=ad.read_h5ad(src);meta=a.uns['biopack']
                if kind in ('fractional_counts','negative_expression'):
                    layer=d['layer'];x=a.X if layer=='X' else a.layers[layer];x=x.astype(np.float64)
                    if sparse.issparse(x):x.data[0]=x.data[0]+0.5 if kind=='fractional_counts' else -1
                    else:x.flat[0]=x.flat[0]+0.5 if kind=='fractional_counts' else -1
                    if layer=='X':a.X=x
                    else:a.layers[layer]=x
                elif kind=='normalization_provenance':meta['normalization']='unrecorded_second_log1p'
                elif kind=='modality':meta['modality']='atac'
                elif kind=='predicted_accessibility':meta['evidence_kind']='predicted'
                elif kind=='gene_activity_as_rna':meta['unit']='atac_gene_activity_proxy'
                elif kind=='duplicate_object':
                    names=list(a.obs_names);names[1]=names[0];a.obs_names=names
                elif kind=='negative_region_start':a.var.iloc[0,a.var.columns.get_loc('start')]=-1
                elif kind=='repeated_subject':
                    values=a.obs.source_subject_id.astype(str).to_numpy();values[1]=values[0];a.obs['source_subject_id']=values
                elif kind=='confounded_batch':a.obs['batch']=a.obs.condition.astype(str).to_numpy()
                elif kind=='reference_version':meta['feature_version']='another_annotation_release'
                else:raise ValueError(kind)
                a.write_h5ad(dst,compression='gzip');del a
            else:
                tab=pd.read_csv(src,sep='\t',dtype=str,keep_default_na=False)
                if kind=='duplicate_pair':tab.loc[1,'atac_id']=tab.loc[0,'atac_id']
                elif kind=='missing_pair':tab=tab.iloc[:-1]
                elif kind=='sample_conflict':tab.loc[0,'sample_id']='another_capture_sample'
                elif kind=='source_pair_conflict':
                    tab.loc[[0,1],'atac_id']=tab.loc[[1,0],'atac_id'].to_numpy()
                elif kind=='missing_training_gene':tab.loc[0,'feature_id']='not_a_measured_reference_gene'
                else:raise ValueError(kind)
                tab.to_csv(dst,sep='\t',index=False)
            d.update(path=dst.name,sha256=sha(dst))
        for name,obj in [('valid.json',req),('invalid.json',neg)]:
            (folder/name).write_text(json.dumps(obj,indent=2)+'\n')
        assert sha(src)==before,'Original source was modified'
        rows.append(dict(id=case['id'],mutation=kind,source_role_sha256=before,valid_sha256=sha(folder/'valid.json'),invalid_sha256=sha(folder/'invalid.json'),status='prepared'))
        (root/'preparation.json').write_text(json.dumps(dict(status='running',cases=rows),indent=2));print(case['id'],flush=True)
    (root/'preparation.json').write_text(json.dumps(dict(status='passed',cases=rows,scope='Single-fault input diagnostics; no biological simulation or algorithm analysis'),indent=2))


if __name__=='__main__':main(Path(sys.argv[1]))

"""Exercise documented native Tangram usages in its existing offline image.

Synthetic execution evidence only; these are NOT additional standardized adapters.
Run with /inputs holding the two earlier fixture requests and /outputs writable.
"""
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd
import anndata as ad
import tangram as tg
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out=Path('/outputs');out.mkdir(exist_ok=True)
checks=[]
for case in (1,2):
    target=out/f'case{case}';target.mkdir(exist_ok=True)
    single=ad.read_h5ad(f'/inputs/case{case}_single_cell.h5ad')
    spatial=ad.read_h5ad(f'/inputs/case{case}_spatial.h5ad')
    # Tangram project_genes lowercases IDs internally. Apply its documented
    # preprocessing consistently, preserving the reversible name mapping.
    original_genes=list(single.var_names)
    if len(set(g.lower() for g in original_genes))!=len(original_genes):
        raise ValueError('Lowercasing would merge feature identities')
    tg.pp_adatas(single,spatial,gene_to_lowercase=True)
    pd.DataFrame({'original_id':original_genes,'native_id':[g.lower() for g in original_genes]}).to_csv(target/'gene_id_conversion.tsv',sep='\t',index=False)
    maps={}
    def check(name,fn):
        start=time.monotonic()
        try:
            fn();checks.append({'case':case,'usage':name,'status':'passed','seconds':time.monotonic()-start})
        except Exception as exc:checks.append({'case':case,'usage':name,'status':'failed','error':type(exc).__name__+': '+str(exc),'seconds':time.monotonic()-start})
        (out/'native-usage-validation.json').write_text(json.dumps({'data_kind':'synthetic','scope':'native original API execution; no shared-contract or accuracy claim','checks':checks},indent=2))
    def mapping(mode):
        args={'mode':mode,'device':'cpu','num_epochs':10,'random_state':1,'density_prior':'uniform','verbose':False}
        if mode=='clusters':args['cluster_label']='label'
        if mode=='constrained':args.update(target_count=single.n_obs-1,lambda_count=1,lambda_f_reg=1)
        value=tg.map_cells_to_space(single,spatial,**args)
        assert value.n_vars==spatial.n_obs and np.isfinite(value.X).all()
        np.testing.assert_allclose(value.X.sum(axis=1),1,atol=1e-5)
        assert value.n_obs==(single.obs.label.nunique() if mode=='clusters' else single.n_obs)
        value.write_h5ad(target/(mode+'_mapping.h5ad'));maps[mode]=value
    for mode in ('cells','clusters','constrained'):check('mapping_'+mode,lambda mode=mode:mapping(mode))
    predictions={}
    def genes(mode):
        predicted=tg.project_genes(maps[mode],single.copy(),cluster_label='label' if mode=='clusters' else None)
        assert list(predicted.obs_names)==list(spatial.obs_names)
        assert np.isfinite(predicted.X).all()
        predicted.uns['biopack']={'semantic_type':'predicted_rna_expression','observed':False}
        predicted.write_h5ad(target/(mode+'_predicted_expression.h5ad'));predictions[mode]=predicted
    for mode in ('cells','clusters'):check('project_genes_'+mode,lambda mode=mode:genes(mode))
    def annotations():
        tg.project_cell_annotations(maps['cells'],spatial,annotation='label')
        scores=spatial.obsm['tangram_ct_pred'];assert scores.shape==(spatial.n_obs,single.obs.label.nunique())
        assert np.isfinite(scores.to_numpy()).all();scores.to_csv(target/'cell_type_scores.tsv',sep='\t')
    check('project_cell_annotations',annotations)
    def comparison():
        scores=tg.compare_spatial_geneexp(predictions['cells'],spatial,single)
        assert len(scores)==single.n_vars and 'score' in scores
        scores.to_csv(target/'gene_agreement.tsv',sep='\t')
    check('compare_spatial_geneexp',comparison)
    def segmentation():
        # Explicit synthetic segmentation fixture; never claim segmentation was inferred.
        spatial.obsm['image_features']=pd.DataFrame({'segmentation_label':[2]*spatial.n_obs,'segmentation_centroid':[[tuple(x),tuple(x+1)] for x in spatial.obsm['spatial']]},index=spatial.obs_names)
        tg.create_segment_cell_df(spatial)
        tg.count_cell_annotations(maps['cells'],single,spatial,annotation='label')
        assigned=tg.deconvolve_cell_annotations(spatial)
        assert 'cluster' in assigned.obs and len(assigned)>0
        assigned.obs.to_csv(target/'synthetic_segment_assignments.tsv',sep='\t')
    check('segmented_annotation_assignment',segmentation)
    def plotting():
        tg.plot_training_scores(maps['cells']);plt.savefig(target/'training_scores.png');plt.close('all')
        assert (target/'training_scores.png').stat().st_size>1000
    check('plot_training_scores',plotting)
    def cv():
        result=tg.cross_val(single,spatial,mode='cells',device='cpu',num_epochs=2,cv_mode='10fold',density_prior='uniform',random_state=1)
        assert np.isfinite(result['avg_test_score'])
        (target/'cross_validation.json').write_text(json.dumps(result))
    check('cross_validation',cv)
print(json.dumps(checks,indent=2))

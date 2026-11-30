from pathlib import Path
import anndata as ad
import pandas as pd
from biopack.common import read_json,write_json,sha256,BioPackError
from biopack.validation import validate_inputs

root=Path(__file__).resolve().parents[2];base=root/'examples/irena'
for name in ('trajectory','modules','grn','refinement','module_network'):
    request=read_json(base/(name+'.json'));task,profile=request['contract_id'].split('/');profile=profile.split('@')[0]
    specpath=root/('task_specs' if task=='grn_inference' else 'extensions')/task/profile/'spec.json'
    spec=read_json(specpath)
    if name=='trajectory':request['inputs']['matrix']['scale']='log1p_normalized'
    elif name=='modules':request['parameters']['n_bins']=1000
    elif name=='grn':
        p=base/'invalid-tfs.tsv';p.write_text('feature_id\nunknown_gene\n')
        request['inputs']['tfs'].update(path=p.name,sha256=sha256(p))
    elif name=='refinement':
        p=base/'invalid-regions.tsv';a=pd.read_csv(base/'regions.tsv',sep='\t');a.loc[0,'start']=-1;a.to_csv(p,sep='\t',index=False)
        request['inputs']['regions'].update(path=p.name,sha256=sha256(p))
    else:
        p=base/'invalid-profiles.h5ad';a=ad.read_h5ad(base/'profiles-fixture.h5ad');a.uns['semantic_type']='pseudobulk_counts';a.write_h5ad(p)
        request['inputs']['profiles'].update(path=p.name,sha256=sha256(p))
    filename='invalid-'+name+'.json';write_json(base/filename,request)
    try:validate_inputs(request,base)
    except BioPackError as exc:code=exc.code
    else:raise AssertionError('Counterexample was accepted')
    spec['examples']=[{'path':f'examples/irena/{name}.json','expected':'passed','data_origin':'Real PBMC development subset; intermediate fixtures from original method'},
                      {'path':f'examples/irena/{filename}','expected':'failed','error_code':code}]
    spec['definition_gaps']=['Independent cross-method scientific review and broader boundary coverage pending; lifecycle remains draft']
    spec['validation_gaps']=['Full validated lifecycle review incomplete; see per-capability real-data/runtime/fidelity evidence, not profile-wide support', 'Full genome and independent publication holdout not validated']
    write_json(specpath,spec)
    print(name,code)

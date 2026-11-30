"""Register an RNA namespace-mapping extension through data files only."""
import copy
import pandas as pd
import anndata as ad
from biopack.common import ROOT,read_json,write_json,sha256

def main():
    relative='extensions/gene_identifier_mapping/bijective_counts'; folder=ROOT/relative
    obj=lambda props:{'type':'object','properties':props,'required':list(props),'additionalProperties':False}
    string={'type':'string','minLength':1}
    mapping=obj({**{k:string for k in ('path','species','source_namespace','source_version','target_namespace','target_version')},'format':{'const':'tsv'},'semantic_type':{'const':'gene_id_mapping'},'sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'}})
    write_json(folder/'input.schema.json',obj({'matrix':{'$ref':'../../../data_types/rna_count_matrix.schema.json'},'mapping':mapping}))
    write_json(folder/'parameters.schema.json',obj({}))
    write_json(folder/'output.schema.json',obj({'path':string,'sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'},'format':{'const':'h5ad'},'semantic_type':{'const':'mapped_rna_counts'}}))
    spec=read_json(ROOT/'task_specs/cell_qc/rna_counts/spec.json')
    spec.update(task_id='gene_identifier_mapping',profile_id='bijective_counts',schema_version='0.1.0',contract_id='gene_identifier_mapping/bijective_counts@0.1.0',name={'en':'Bijective RNA gene identifier mapping','zh':'RNA 基因标识的一对一映射'},aliases=['gene namespace mapping'],domains=['scrna'],priority='extension_demo',goal='Rename gene IDs using an explicit complete bijection while preserving counts and cells exactly',scope='Measured raw RNA counts, cell observations, one-to-one feature namespace mapping',excludes='Many-to-one aggregation, ortholog inference, feature dropping, abundance conversion',input_schema=relative+'/input.schema.json',parameter_schema=relative+'/parameters.schema.json',output_schema=relative+'/output.schema.json',inputs=[{'role':'matrix','type':'rna_count_matrix','cardinality':1,'required':True,'identity':'Explicit cells by genes, selected raw count layer'},{'role':'mapping','type':'gene_id_mapping','cardinality':1,'required':True,'identity':'TSV source_id,target_id; unique nonempty source and target IDs; complete source gene set'}],outputs={'core':{'format':'h5ad','semantic_type':'mapped_rna_counts','fields':['X','layers/counts','obs_names','var_names','var/source_feature_id','uns/mapping'],'order':'Cells and features retain original order; only feature names change','units':'Nonnegative integer molecules; values exactly preserved','missing':'No loss or null IDs permitted'}},semantic_constraints=['Species and source namespace/version must match matrix','Mapping must be a complete bijection; duplicates and missing genes rejected','Source mapping biological correctness remains user-declared'],allowed_conversions=['Sparse-preserving bijective rename with exact value checks'],forbidden_conversions=['Implicit dropping','Summing duplicate target IDs','Ortholog inference','Changing count values'],validators={'input':'biopack.gene_mapping:inputs','output':'biopack.gene_mapping:outputs'},definition_gaps=[],validation_gaps=['Development extension only; external annotation-resource review and container runtime acceptance not completed'],history=[{'version':'0.1.0','change':'Initial RNA-only extension, independent of 40-family initialization'}])
    req=read_json(ROOT/'examples/fixtures/qc.json'); req['contract_id']=spec['contract_id']; req['parameters']={}
    a=ad.read_h5ad(ROOT/'examples/fixtures/rna.h5ad'); d=req['inputs']['matrix']
    f=ROOT/'examples/fixtures/gene-map.tsv'; pd.DataFrame({'source_id':a.var_names,'target_id':['mapped_'+x for x in a.var_names]}).to_csv(f,sep='\t',index=False)
    req['inputs']['mapping']={'path':f.name,'format':'tsv','semantic_type':'gene_id_mapping','sha256':sha256(f),'species':d['species'],'source_namespace':d['feature_namespace'],'source_version':d['feature_version'],'target_namespace':'fixture_target_gene_id','target_version':'fixture-v1'}
    write_json(ROOT/'examples/fixtures/gene-map.json',req)
    bad=copy.deepcopy(req); bad['inputs']['mapping']['sha256']='0'*64; write_json(ROOT/'examples/fixtures/gene-map.invalid.json',bad)
    spec['examples']=[{'path':'examples/fixtures/gene-map.json','expected':'passed','data':'synthetic'},{'path':'examples/fixtures/gene-map.invalid.json','expected':'E_CHECKSUM','data':'synthetic'}]
    write_json(folder/'spec.json',spec)
    ep=ROOT/'taxonomy/extensions.json'; extensions=read_json(ep) if ep.exists() else {'specs':[]}
    if relative+'/spec.json' not in extensions['specs']: extensions['specs'].append(relative+'/spec.json')
    extensions['policy']='Trusted reviewed registration only; cannot override existing contracts'; write_json(ep,extensions)
    path=ROOT/'tools/registry.json'; registry=read_json(path)
    if not any(x['tool_id']=='biopack-gene-map' for x in registry['tools']):
        registry['tools'].append({'tool_id':'biopack-gene-map','contract_id':spec['contract_id'],'adapter':'biopack.gene_mapping:run','adapter_version':'0.1.0','package':'biopack','version':'0.2.0','original_entrypoint':'biopack.gene_mapping.run','source':{'kind':'project_reference_implementation','note':'Namespace-mapping demo, not an external algorithm'},'assets':[],'image':None,'sif':None})
        write_json(path,registry)
    print(spec['contract_id'])

if __name__=='__main__': main()

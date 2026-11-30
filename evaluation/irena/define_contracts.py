"""Author reusable RNA contracts and fixed original-method bridges; no scheduler changes."""
from pathlib import Path
import copy
from biopack.common import read_json,write_json
root=Path(__file__).resolve().parents[2]
def object_schema(properties,required=None):return {'type':'object','properties':properties,'required':list(properties) if required is None else required,'additionalProperties':False}
def descriptor(semantic,fmt,extra=None):
    return object_schema({'path':{'type':'string','minLength':1},'sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'},'format':{'const':fmt},'semantic_type':{'const':semantic},**(extra or {})})
def integer(low,high):return {'type':'integer','minimum':low,'maximum':high}
def number(low,high):return {'type':'number','minimum':low,'maximum':high}
count={'$ref':'../../../data_types/rna_count_matrix.schema.json'}
log={'$ref':'../../../data_types/rna_log_matrix.schema.json'}
network=descriptor('network','tsv')
profile=descriptor('pseudotime_binned_expression_profiles','h5ad')
regions=descriptor('gene_linked_intervals','tsv',{'species':{'type':'string','minLength':1},'assembly':{'type':'string','minLength':1},'feature_namespace':{'type':'string','minLength':1},'coordinates':{'const':'0_based_half_open'}})
definitions=[
 ('trajectory_inference','rna_counts_unrooted','RNA counts to unrooted pseudotime','RNA 计数到无生物学根声明的伪时间',{'matrix':count},{},'rna_counts_with_pseudotime','h5ad',['obs/Pseudotime','obs_names','var_names','X'],'Raw observed RNA counts; algorithm chooses a root. Relative pseudotime is inferred order, not biological time. Expression values and identities must be preserved.'),
 ('gene_module_detection','pseudotime_binned_expression','Gene modules from pseudotime-binned RNA','伪时间分箱 RNA 的基因模块',{'matrix':log,'pseudotime':count},{'n_bins':integer(4,1000),'n_modules':integer(2,100)},'pseudotime_binned_expression_profiles','h5ad',['X','obs_names','var_names','var/module_id','var/gene_symbol'],'Log-normalized observed RNA and explicit cell-aligned inferred pseudotime. Output bins are not biological samples or pseudobulk replicates. Rows are bins, columns genes, values row-standardized profiles; empty bins may be dropped and must be counted.'),
 ('grn_refinement','region_motif_filter','Region motif evidence filtering of TF-target edges','按区域 motif 证据筛选 TF-target 边',{'network':network,'regions':regions},{'motif_p_value':number(1e-10,0.1)},'network','tsv',['tf_id','target_id','score','score_kind','rank','effect_sign'],'Filter an existing TF-target network by motif binding evidence in explicitly gene-linked regions. Preserve original scores and score kinds; genomic regions are used as declared, not silently reinterpreted as promoters. Motif and compatible reference assets belong to implementation descriptors.'),
 ('regulatory_module_analysis','signed_tf_targets','Directional regulatory module statistics','有方向调控边的模块统计',{'network':network,'profiles':profile},{'minimum_edge_score':number(0,1),'tf_log_fdr':number(0,300),'module_fdr':number(1e-10,1)},'regulatory_module_statistics','json',['tf_module_links','module_links','score_semantics','input_edges'],'Existing candidate edge weights and gene-module expression profiles yield inferred signs and hypergeometric TF/module associations. TF-wide significance and per-module adjusted p-values are distinct. Correlation signs are associations, not proven activation or repression. Empty significant-module results are legitimate only after actual statistical execution.'),
]
template=read_json(root/'extensions/gene_identifier_mapping/bijective_counts/spec.json')
registry=read_json(root/'taxonomy/extensions.json')
records=[]
for task,mode,en,zh,inputs,params,semantic,fmt,fields,scope in definitions:
    base=f'extensions/{task}/{mode}';cid=f'{task}/{mode}@0.1.0'
    spec=copy.deepcopy(template)
    spec.update(task_id=task,profile_id=mode,contract_id=cid,name={'en':en,'zh':zh},aliases=[],domains=['scrna'],priority='rna_workflow_extension',goal=en,scope=scope,excludes='Unrelated modalities, causal effects, inferred pairing, biological-replicate condition tests and generic arbitrary-file workflows',input_schema=base+'/input.schema.json',parameter_schema=base+'/parameters.schema.json',output_schema=base+'/output.schema.json',inputs=[{'role':k,'type':v.get('properties',{}).get('semantic_type',{}).get('const',v.get('$ref','').split('/')[-1]),'cardinality':1,'required':True,'identity':'Explicit identity and checksum; see input schema and content validator'} for k,v in inputs.items()],outputs={'core':{'format':fmt,'semantic_type':semantic,'fields':fields,'order':'Trajectory cells and module-profile genes retain input order; networks ranked; association lists preserve original statistical result order','units':scope,'missing':'No missing identities or fabricated scores. Module lists may be empty after a real test; log-p underflow represented as null and documented.'}},semantic_constraints=[scope,'File checksums, unique IDs, matrix scales, cell correspondence and network membership are checked','No implicit transformation or redefinition of statistical units'],allowed_conversions=['Declared sparse MatrixMarket bridge to original R functions; bounded original densification recorded','Explicit mapping of original fields; retain original intermediate statistics'],forbidden_conversions=['Counts inferred from filename','Pseudotime used as real time','Binned profiles called biological pseudobulk','Predicted edges called causal effects'],validators={'input':'biopack.irena:inputs','output':'biopack.irena:outputs'},examples=[],definition_gaps=['Independent cross-method review and complete positive/negative fixture coverage pending'],validation_gaps=['Draft development interface; no validated lifecycle claim','Native method consistency and full reference coverage must be recorded per capability'],basis=['Pinned IReNA source and tutorials at commit 7441264a37676f6e3e2eb34f6e2419e4eb1007a5','User RNA/ATAC scope and explicit scRNA-only route'],history=[{'version':'0.1.0','change':'Initial reusable scientific mode; developer-authored extension, not autonomous unseen-task success'}])
    write_json(root/base/'spec.json',spec);write_json(root/base/'input.schema.json',object_schema(inputs));write_json(root/base/'parameters.schema.json',object_schema(params));write_json(root/base/'output.schema.json',descriptor(semantic,fmt))
    location=base+'/spec.json'
    if location not in registry['specs']:registry['specs'].append(location)
    records.append((task,cid))
write_json(root/'taxonomy/extensions.json',registry)
grn_path=root/'task_specs/grn_inference/expression_tf_targets/spec.json'
grn=read_json(grn_path);grn['validators']={'input':'biopack.irena:inputs','output':'biopack.irena:outputs'}
grn['definition_gaps']=['Independent scientific review and positive/negative fixture coverage pending; lifecycle remains draft']
write_json(grn_path,grn);records.append(('grn_inference',grn['contract_id']))
tool_registry=read_json(root/'tools/registry.json')
for task,cid in records:
    key='irena-'+task.replace('_','-')
    tool={'tool_id':key,'contract_id':cid,'adapter':'biopack.irena:run','adapter_version':'0.1.0','package':'biopack','version':'0.99.0','original_entrypoint':{'trajectory_inference':'IReNA::get_pseudotime; add_pseudotime','gene_module_detection':'IReNA::irena_step1','grn_inference':'GENIE3::GENIE3; getLinkList','grn_refinement':'IReNA::identify_region_tfs; filter_regulation_fimo','regulatory_module_analysis':'IReNA::add_regulation_type; network_analysis'}[task],'source':{'url':'https://github.com/jiang-junyao/IReNA','version':'7441264a37676f6e3e2eb34f6e2419e4eb1007a5','loading':'Original functions sourced unchanged; full optional R package dependencies not installed'},'status':'adapted_not_validated','origin':'upstream_adapter_manual_development','assets':[],'embedded_assets':'Pinned original motif annotations/PWMs and UCSC hg38 chr20; checksums in image receipt; current refinement capability restricted to this reference subset','image':'biopack/irena-workflow:development','sif':None,'runtime_validation':{'docker':'not_run','apptainer':'not_run','singularity':'not_run'}}
    tool_registry['tools']=[t for t in tool_registry['tools'] if t['tool_id']!=key]+[tool]
write_json(root/'tools/registry.json',tool_registry)
print({'draft_extensions':len(definitions),'fixed_bridges':len(records),'validated_profiles_added':0})

"""Reproducible default-pack authoring; never promotes scientific validation status."""
from pathlib import Path
import json
import yaml
ROOT=Path(__file__).resolve().parents[1]
def obj(p):return {'type':'object','properties':p,'required':list(p),'additionalProperties':False}
SOURCES={
 'scanpy':'https://scanpy.readthedocs.io/en/stable/index.html',
 'signac':'https://stuartlab.org/signac/articles/pbmc_vignette.html',
 'anndata':'https://github.com/scverse/anndata',
 'mudata':'https://github.com/scverse/mudata',
 'spatialdata':'https://spatialdata.scverse.org/en/stable/design_doc.html',
 'squidpy':'https://squidpy.readthedocs.io/en/stable/api.html',
 'tangram':'https://tangram-sc.readthedocs.io/en/latest/classes/tangram.mapping_utils.map_cells_to_space.html',
 'tangram_code':'https://github.com/broadinstitute/Tangram',
 'cell2location':'https://cell2location.readthedocs.io/en/latest/',
 'multivi':'https://docs.scvi-tools.org/en/stable/tutorials/notebooks/multimodal/MultiVI_tutorial.html',
 'wnn':'https://satijalab.org/seurat/reference/findmultimodalneighbors',
 'deseq2':'https://bioconductor.org/packages/release/bioc/html/DESeq2.html',
 'diffbind':'https://www.bioconductor.org/packages/release/bioc/html/DiffBind.html'}
data={
 'rna_reference_counts':{'executable':True,'constants':{'semantic_type':'rna_reference_counts','modality':'rna','scale':'raw_counts','observation_unit':'cell','unit':'molecule'},'metadata':['tissue']},
 'spatial_rna_counts':{'executable':True,'constants':{'semantic_type':'spatial_rna_counts','modality':'rna','scale':'raw_counts','observation_unit':'spatial_location','unit':'molecule'},'metadata':['tissue','coordinate_system','coordinate_unit']},
 'cell_location_probabilities':{'executable':True,'constants':{'semantic_type':'cell_location_probabilities','modality':'mapping','scale':'probability','observation_unit':'cell','unit':'probability'},'metadata':['tissue'],'content_rules':['Rows sum to one; values in [0,1]; var_names are spatial location IDs, not genes']},
 'spatial_coordinates':{'executable':False,'format':'TSV object_id,sample_id,x,y[,z] or AnnData.obsm.spatial','meaning':'Explicit coordinate frame, axis names and physical/pixel units; transformations separate'},
 'spatial_image':{'executable':False,'format':'OME-Zarr/OME-TIFF','meaning':'Channel-labelled image with scale, coordinate transform and image source version'},
 'segmentation_labels':{'executable':False,'format':'OME-Zarr label image + object table','meaning':'Integer instance IDs aligned to image grid; cell identity and mask origin required'},
 'molecule_points':{'executable':False,'format':'Parquet/TSV or SpatialData points','meaning':'Molecule ID, gene ID, x/y[/z], sample, coordinate frame, assignment status'},
 'multimodal_observations':{'executable':False,'format':'h5mu or separate h5ad files + explicit identity mapping','meaning':'Per-modality feature spaces; measured pairing separate from inferred matching; missing modality explicit'},
 'spatial_graph':{'executable':False,'format':'AnnData.obsp CSR or edge TSV','meaning':'Node IDs, directedness, physical distances and graph construction rule required'},
 'spatial_abundance':{'executable':False,'format':'h5ad spatial locations by cell types','meaning':'Nonnegative estimated cell abundance; cannot relabel as fractions or observed cell counts'}}
mapping={'contract_id':'spatial_mapping/cell_to_location@1.0.0','name':'单细胞到空间位置的概率映射','domains':['scrna','spatial'],'goal':'Fit a cell-by-location probability map from observed RNA counts in a single-cell reference and spatial locations of the same tissue. No one-to-one measured pairing claim.',
 'inputs':[{'role':'single_cell','type':'rna_reference_counts'},{'role':'spatial','type':'spatial_rna_counts'}],
 'parameters':obj({'feature_policy':{'const':'intersection'},'density_prior':{'enum':['uniform','rna_count_based']},'max_epochs':{'type':'integer','minimum':1,'maximum':10000}}),
 'output':{'format':'h5ad','semantic_type':'cell_location_probabilities','filename':'mapping.h5ad','obs':'single_cell.obs','var':'spatial.obs','nonnegative':True,'row_sum_one':True,'unit':'probability'},
 'checks':[{'kind':'shared_features','roles':['single_cell','spatial'],'keys':[]},{'kind':'equal_metadata','roles':['single_cell','spatial'],'keys':['species','feature_namespace','feature_version','tissue'] }],
 'basis':[SOURCES['tangram'],SOURCES['tangram_code']], 'limitations':['Only count-input cell mapping; cluster/constrained mapping requires distinct profiles','Spatial locations may be spots or segmented cells; their declared IDs and units must be preserved','Methods unable to produce row-normalized cell-to-location probabilities cannot claim this contract','Synthetic fixture tests interface execution only; real spatial data and original-method fidelity separately required']}
projection={'contract_id':'spatial_expression_prediction/reference_projection@1.0.0','name':'按已给空间映射投影参考表达','domains':['scrna','spatial'],'goal':'Project measured reference RNA counts through a supplied cell-to-location probability matrix into estimated spatial expression. Not measured expression or count quantification.',
 'inputs':[{'role':'reference','type':'rna_reference_counts'},{'role':'mapping','type':'cell_location_probabilities'}], 'parameters':obj({}),
 'output':{'format':'h5ad','semantic_type':'predicted_spatial_expression','filename':'prediction.h5ad','obs':'mapping.var','var':'reference.var','nonnegative':True,'row_sum_one':False,'unit':'estimated_molecule'},
 'checks':[{'kind':'axis_equal','roles':['reference','mapping'],'keys':['obs']},{'kind':'equal_metadata','roles':['reference','mapping'],'keys':['species','tissue']}],
 'basis':[SOURCES['tangram_code']], 'limitations':['Input mapping is inferred, not experimental pairing','No log transform, sum normalization or integer rounding implied; raw projected expression preserves its estimated scale']}
rows=[
 ('spatial_qc','count_locations','空间测量质控',['spatial counts','location metadata','QC thresholds'],'location QC table, retain mask','Spot/cell/molecule modes distinct; imaging QC requires images','scanpy'),
 ('spatial_graph_construction','coordinate_neighbors','空间邻接图',['object IDs','sample-specific coordinates','distance units','radius/k rule'],'sparse graph and distances','No cross-slide edges without an explicit registration transform','squidpy'),
 ('spatial_variable_features','graph_autocorrelation','空间变异特征',['expression with declared scale','spatial graph','permutation settings'],'feature statistic, pvalue, adjusted pvalue, method and null definition','Moran/Geary statistics retain their identities; spatial association is not condition DE','squidpy'),
 ('spatial_domain_identification','expression_coordinates','空间域识别',['expression','coordinates/graph','sample IDs'],'location domain labels, optional embedding','Domain labels differ from cell-type labels and histology segmentation','squidpy'),
 ('spatial_deconvolution','reference_fractions','空间细胞类型比例',['spatial counts','labelled scRNA reference or type signature','type IDs'],'location-by-type proportions with row sum one','Fractions require an explicit sum-to-one definition; do not normalize abundance silently','cell2location'),
 ('spatial_deconvolution','reference_abundance','空间细胞类型丰度',['spatial counts','type signatures','sample design','capture/count priors'],'location-by-type estimated abundance, optional uncertainty','Absolute counts, relative scores and posterior abundance use separate profiles','cell2location'),
 ('spatial_annotation_projection','type_weights','空间细胞类型权重投影',['cell-location mapping','aligned reference labels'],'location-by-type weights','No probability, fraction or single cell assignment claim without declared transformation','tangram_code'),
 ('spatial_neighborhood_enrichment','label_permutation','空间邻域富集',['spatial graph','cell/domain labels','sample-restricted permutation plan'],'type-pair observed/expected counts, score, null and test status','Biological sample replication not replaced by individual cells','squidpy'),
 ('spatial_cooccurrence','distance_bins','空间共现分析',['coordinates','labels','distance-bin boundaries','sample IDs'],'type-pair co-occurrence by distance bin','Distance units and edge/boundary corrections explicitly declared','squidpy'),
 ('spatial_communication','proximity_ligand_receptor','空间约束通讯',['RNA expression','spatial graph','groups','versioned ligand-receptor resource'],'sender/receiver ligand-receptor scores and statistical status','Inferred association, not established communication or causality','squidpy'),
 ('spatial_registration','slice_transform','切片配准',['moving/fixed coordinates or images','landmarks when required','coordinate systems'],'transform plus transformed coordinates and residual diagnostics','Affine/nonrigid and image/point modes separate; no implicit unit conversion','spatialdata'),
 ('spatial_segmentation','image_instances','空间图像分割',['channel-labelled image','pixel scale','model asset'],'integer instance mask, object geometry, uncertainty if available','Segmentation does not assign cell types; pretrained model assets must be verified','spatialdata'),
 ('spatial_molecule_assignment','points_to_instances','分子到细胞分配',['molecule coordinates and genes','instance labels','common coordinate transform'],'molecule assignment, cell count matrix, unassigned records','Observed molecule assignment differs from imputed expression; preserve source molecules','spatialdata'),
 ('spatial_multimodal_integration','paired_rna_atac_coordinates','空间 RNA+ATAC 联合表征',['RNA','ATAC','explicit same-object mapping','coordinates'],'joint embedding with modality/missingness map','Joint embedding is not a corrected expression matrix; pairing provenance required','multivi'),
 ('multimodal_graph_construction','paired_reductions','配对多模态邻接图',['per-modality embeddings','verified object mapping','neighbor settings'],'weighted neighbor graph and modality weights','Graph output separate from joint embedding; unrelated barcodes cannot define pairing','wnn'),
 ('spatial_prediction_evaluation','heldout_features','空间预测留出评测',['observed spatial RNA','predicted spatial RNA','frozen training/test gene split'],'held-out per-gene metrics and evaluation provenance','Evaluation genes must not be used in fitting or feature selection','tangram_code')]
survey=[{'contract_id':f'{task}/{profile}@1.0.0','task_id':task,'profile_id':profile,'name':name,'domains':['spatial'] if task!='multimodal_graph_construction' else ['rna_atac'],'lifecycle':'draft','inputs':[{'role':str(i+1),'meaning':s,'required':True} for i,s in enumerate(ins)],'core_output':out,'profile_boundary':boundary,'basis':[SOURCES[src]],'content_validation':'not_implemented','gaps':['Executable physical schema, content rules and paired positive/negative fixtures required before default execution','No method or runtime acceptance inferred from this survey']} for task,profile,name,ins,out,boundary,src in rows]
role_types={
 'spatial_qc':[('matrix','spatial_rna_counts','h5ad'),('locations','spatial_coordinates','tsv')],
 'spatial_graph_construction':[('coordinates','spatial_coordinates','tsv')],
 'spatial_variable_features':[('matrix','spatial_expression','h5ad'),('graph','spatial_graph','h5ad')],
 'spatial_domain_identification':[('matrix','spatial_expression','h5ad'),('coordinates','spatial_coordinates','tsv')],
 'spatial_deconvolution':[('spatial','spatial_rna_counts','h5ad'),('reference','cell_type_signatures','h5ad')],
 'spatial_annotation_projection':[('mapping','cell_location_probabilities','h5ad'),('labels','cell_labels','tsv')],
 'spatial_neighborhood_enrichment':[('graph','spatial_graph','h5ad'),('labels','cell_labels','tsv')],
 'spatial_cooccurrence':[('coordinates','spatial_coordinates','tsv'),('labels','cell_labels','tsv')],
 'spatial_communication':[('matrix','spatial_expression','h5ad'),('graph','spatial_graph','h5ad'),('labels','cell_labels','tsv'),('ligand_receptors','ligand_receptor_database','tsv')],
 'spatial_registration':[('moving','spatial_coordinates','tsv'),('fixed','spatial_coordinates','tsv'),('landmarks','registration_landmarks','tsv')],
 'spatial_segmentation':[('image','spatial_image','ome_tiff')],
 'spatial_molecule_assignment':[('molecules','molecule_points','parquet'),('labels','segmentation_labels','ome_tiff')],
 'spatial_multimodal_integration':[('rna','spatial_rna_counts','h5ad'),('atac','atac_count_matrix','h5ad'),('pairing','paired_modalities','tsv')],
 'multimodal_graph_construction':[('rna_embedding','embedding','h5ad'),('atac_embedding','embedding','h5ad'),('pairing','paired_modalities','tsv')],
 'spatial_prediction_evaluation':[('observed','spatial_expression','h5ad'),('predicted','predicted_spatial_expression','h5ad'),('gene_split','heldout_gene_split','tsv')]}
parameters={
 'spatial_qc':obj({'min_counts':{'type':'integer','minimum':0},'min_genes':{'type':'integer','minimum':0}}),
 'spatial_graph_construction':obj({'radius':{'type':'number','exclusiveMinimum':0},'unit':{'enum':['micrometer','pixel']}}),
 'spatial_variable_features':obj({'statistic':{'enum':['moran_i','geary_c']},'permutations':{'type':'integer','minimum':1}}),
 'spatial_domain_identification':obj({'n_domains':{'type':'integer','minimum':2}}),
 'spatial_deconvolution':obj({'reference_kind':{'const':'cell_type_signature'}}),
 'spatial_annotation_projection':obj({'label_column':{'type':'string','minLength':1}}),
 'spatial_neighborhood_enrichment':obj({'permutations':{'type':'integer','minimum':1}}),
 'spatial_cooccurrence':obj({'distance_bins':{'type':'array','items':{'type':'number','minimum':0},'minItems':2}}),
 'spatial_communication':obj({'permutations':{'type':'integer','minimum':1}}),
 'spatial_registration':obj({'transform_kind':{'const':'affine'}}),
 'spatial_segmentation':obj({'channel':{'type':'string','minLength':1}}),
 'spatial_molecule_assignment':obj({'outside_mask':{'const':'unassigned'}}),
 'spatial_multimodal_integration':obj({'n_components':{'type':'integer','minimum':1}}),
 'multimodal_graph_construction':obj({'n_neighbors':{'type':'integer','minimum':1}}),
 'spatial_prediction_evaluation':obj({'metric':{'enum':['cosine','pearson','rmse']}})}
for row in survey:
 row['input_requirements']=row.pop('inputs')
 row['inputs']=[{'role':role,'type':kind,'format':fmt,'required':True,'cardinality':1} for role,kind,fmt in role_types[row['task_id']]]
 row['parameter_schema']=parameters[row['task_id']]
 row['output_format']='h5ad' if row['task_id'] in ('spatial_deconvolution','spatial_graph_construction','spatial_annotation_projection','spatial_multimodal_integration','multimodal_graph_construction') else 'ome_tiff' if row['task_id']=='spatial_segmentation' else 'tsv'
existing=[]
paths=sorted((ROOT/'task_specs').glob('*/*/spec.json'))+[ROOT/p for p in json.loads((ROOT/'taxonomy/extensions.json').read_text())['specs']]
for p in paths:
 s=json.loads(p.read_text(encoding='utf-8')); existing.append({'contract_id':s['contract_id'],'spec':p.relative_to(ROOT).as_posix(),'domains':s['domains'],'inputs':s['inputs'],'outputs':s['outputs'],'boundary':s['scope'],'lifecycle':s['lifecycle'],'has_content_validators':all(s['validators'].values())})
pack={'version':'1.0.0','researched_on':'2026-11-23','scope':{'enabled':['bulk_rna','bulk_atac','scrna','scatac','spatial','rna_atac'],'user_labels':['bulkRNA','bulkATAC','scRNA','scATAC','空间组','scmultiome'],'multiome':'RNA+ATAC; paired, unpaired and partially paired are separate profiles','not_default':['ADT/protein','metabolomics','methylation','DNA variants','microbiome']},'resolution':{'order':['explicit_user_contract','compatible_existing_contract','LLM_declarative_proposal'],'unknown_contract':'Generate a versioned data-only definition, compile trusted validators, freeze it, then adapt and test. Missing catalogue entry alone is not a failure.','new_semantics':'Report the exact missing content rule or data requirement; never accept arbitrary files/outputs.','user_precedence':'Explicit custom interfaces are checked against real capabilities; conflicts are reported instead of silently reverting to defaults.','validation':'Input/output structure and content, actual execution and scientific fidelity are separate states.'},'sources':[{'id':k,'url':v,'accessed':'2026-11-23','kind':'official_documentation_or_repository','version_note':'Survey reference, not a dependency pin'} for k,v in SOURCES.items()],'data_types':data,'inherited_profiles':existing,'executable_definitions':[mapping,projection],'survey_profiles':survey,'shared_semantics':['Unique object/feature IDs and explicit axis direction','Observed counts, normalized/log values, estimated counts and predictions distinct','Biological samples, technical replicates and individual cells distinct','Assembly and interval coordinates mandatory for ATAC','Physical coordinate frames, pixel scales and sample boundaries explicit in spatial data','Measured pairs distinguished from inferred matches; missing modalities retained','Reference/model/database version and checksum recorded','Sparse matrices preserved unless original algorithm explicitly requires dense data','No default path, field name or file extension establishes biological meaning']}
(ROOT/'interfaces').mkdir(exist_ok=True)
(ROOT/'interfaces/defaults.yaml').write_text(yaml.safe_dump(pack,allow_unicode=True,sort_keys=False),encoding='utf-8')
custom={'version':'1.0.0','mode':'custom','description':'本实验室细胞注释接口：输入 query/reference，输出 cell_id、cell_type、confidence。','preferred_contracts':['cell_annotation/lab_reference_transfer@1.0.0'],'contracts':[{'contract_id':'cell_annotation/lab_reference_transfer@1.0.0','name':'实验室参考注释接口','domains':['scrna'],'goal':'Transfer labels from a labelled RNA reference to query cells in an identical log-expression feature space. Preserve every query cell.','inputs':[{'role':'query','type':'rna_log_matrix'},{'role':'reference','type':'rna_log_matrix'}],'parameters':obj({}),'output':{'format':'tsv','semantic_type':'cell_annotation','filename':'labels.tsv','obs':'query.obs','unit':'label_and_optional_probability','identity_column':'cell_id','columns':{'cell_id':{'type':'string','minLength':1},'cell_type':{'type':'string','minLength':1},'confidence':{'type':['number','null'],'minimum':0,'maximum':1},'assignment_status':{'enum':['assigned','unassigned'],'type':'string'}}},'checks':[{'kind':'axis_equal','roles':['query','reference'],'keys':['var']},{'kind':'equal_metadata','roles':['query','reference'],'keys':['species','feature_namespace','feature_version','normalization']},{'kind':'obs_columns','roles':['reference'],'keys':['label']}],'basis':['User-defined public names; common reference-transfer semantics',SOURCES['scanpy']],'limitations':['confidence is a probability or null, never an uncalibrated similarity relabelled as probability','Original-method comparison and real label accuracy remain separate']} ]}
(ROOT/'examples/interfaces').mkdir(exist_ok=True)
(ROOT/'examples/interfaces/custom-annotation.yaml').write_text(yaml.safe_dump(custom,allow_unicode=True,sort_keys=False),encoding='utf-8')
print(json.dumps({'inherited_profiles':len(existing),'new_executable_definitions':2,'survey_profiles':len(survey),'sources':len(SOURCES)}))

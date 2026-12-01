from pathlib import Path
import json,copy
ROOT=Path(__file__).resolve().parents[1]/'.development/gpb-0.8.4rc10'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')

def main():
    rel=Path('extensions/multimodal_integration/paired_rna_atac_neighborhood');out=ROOT/rel;assert not out.exists()
    old=ROOT/'task_specs/multimodal_integration/paired_rna_atac_presence'
    inp=read(old/'input.schema.json');inp['properties']['atac']={'$ref':'../../../data_types/atac_insertion_counts.schema.json'}
    params={'type':'object','properties':{'n_components':{'type':'integer','minimum':3,'maximum':100},'n_rna_features':{'type':'integer','minimum':100,'maximum':10000},'n_neighbors':{'type':'integer','minimum':2,'maximum':100},'clustering_resolution':{'type':'number','exclusiveMinimum':0,'maximum':10},'umap_min_dist':{'type':'number','minimum':0,'maximum':1}},'required':['n_components','n_rna_features','n_neighbors','clustering_resolution','umap_min_dist'],'additionalProperties':False}
    output=read(old/'output.schema.json');output['properties']['path']={'const':'joint_graph.h5ad'};output['properties']['semantic_type']={'const':'joint_neighborhood_graph'}
    spec=copy.deepcopy(read(old/'spec.json'));spec.update(profile_id='paired_rna_atac_neighborhood',contract_id='multimodal_integration/paired_rna_atac_neighborhood@1.0.0',name={'en':'Paired RNA/ATAC joint neighborhood and partition','zh':'配对RNA/ATAC联合邻域、聚类与可视化'},priority='extension',
        scope='Complete measured pairs of raw RNA counts and ATAC insertion counts; joint undirected weighted neighbor graph, cell partition and 2-D joint visualization. All source-filtered objects retained. Method-native preprocessing and dimensions are recorded.',
        excludes='Unpaired modalities, binary presence replacing insertion magnitude, latent coordinates presented as a graph, inferred matches, manual cell-type annotation or motif interpretation.',
        input_schema=(rel/'input.schema.json').as_posix(),parameter_schema=(rel/'parameters.schema.json').as_posix(),output_schema=(rel/'output.schema.json').as_posix(),
        outputs={'core':{'semantic_type':'joint_neighborhood_graph','format':'h5ad','fields':['X','obs/rna_id','obs/atac_id','obs/sample_id','obs/cluster','obsm/joint_umap','uns/biopack'],
            'order':'RNA object IDs on both sparse graph axes; ATAC identity follows explicit pairing table, never row position.',
            'units':'Finite nonnegative symmetric affinity weights, arbitrary cluster labels, two visualization coordinates; weights are not calibrated probabilities and UMAP is not a learned biological latent space.',
            'missing':'No missing pair, graph row, cluster or coordinate; no implicit cell dropping.'}},
        validators={'input':'biopack.paired_neighborhood:validate_input','output':'biopack.paired_neighborhood:validate_output'},
        semantic_constraints=['Raw observed RNA and measured ATAC insertion counts retain separate feature spaces.','Pairing requires explicit complete mapping and matching samples, source IDs and captures when available.','source_verified denotes consistent source metadata, not independent biological authentication.','Method-specific preprocessing, selected features and native graph meanings must be recorded. No implicit input filtering or count-unit changes.','Graph degree, cluster identities, and coordinate values may differ between compatible methods; only the common result meaning is promised.'],
        allowed_conversions=['Sparse axis/format conversion preserving IDs and order.','Align ATAC columns to explicit RNA mapping.','Documented method-native normalization, feature selection and reduction.'],
        forbidden_conversions=['Inferring pairs from equal barcodes or row position','Densifying the complete ATAC matrix','Relabelling binary values or gene activity as insertion counts','Replacing cluster labels with cell types','Changing input objects to force dimensional compatibility'],
        validation_gaps=['Real complete-input execution and independent reference comparisons pending; lifecycle remains draft.'],examples=[],definition_gaps=[],
        history=[{'version':'1.0.0','change':'New joint-neighborhood workflow profile; latent and binary-presence profiles unchanged.'}],
        basis=['https://doi.org/10.1016/j.cell.2021.04.048','https://github.com/satijalab/seurat/blob/5c0a2665e26e6e0b1b2527a823b526d15d76d5a3/vignettes/weighted_nearest_neighbor_analysis.Rmd'])
    spec['inputs'][1]['type']='atac_insertion_counts'
    for n,v in [('input.schema.json',inp),('parameters.schema.json',params),('output.schema.json',output),('spec.json',spec)]:write(out/n,v)
    p=ROOT/'taxonomy/extensions.json';reg=read(p);reg['specs'].append((rel/'spec.json').as_posix());write(p,reg)
    print(spec['contract_id'])

if __name__=='__main__':main()

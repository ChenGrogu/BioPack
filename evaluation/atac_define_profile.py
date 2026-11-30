"""Materialize a new development profile; never rewrite an existing interface."""
import copy
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json

folder = ROOT/'task_specs/dimensionality_reduction/atac_insertion_embedding'
assert not folder.exists(), 'Do not overwrite a frozen definition'
folder.mkdir()
dtype = read_json(ROOT/'data_types/atac_count_matrix.schema.json')
p = dtype['properties']
for key, value in {'semantic_type':'atac_insertion_counts','unit':'insertion', 'normalization':'none',
                   'feature_namespace':'assembly:chrom:start-end', 'counting_rule':'deduplicated_fragment_ends_in_regions',
                   'evidence_kind':'measured'}.items():
    p[key]={'const':value}
for key in ('region_set_sha256','source_sha256'):
    p[key]={'type':'string','pattern':'^[a-f0-9]{64}$'}
for key in ('producer','producer_version'):
    p[key]={'type':'string','minLength':1}
p['chromosome_style']={'enum':['chr','no_chr']}
dtype['required']=list(p)
write_json(ROOT/'data_types/atac_insertion_counts.schema.json',dtype)
write_json(folder/'input.schema.json',{'type':'object','properties':{'matrix':{'$ref':'../../../data_types/atac_insertion_counts.schema.json'}},'required':['matrix'],'additionalProperties':False})
write_json(folder/'parameters.schema.json',{'type':'object','properties':{'n_components':{'type':'integer','minimum':2,'maximum':100}},'required':['n_components'],'additionalProperties':False})
write_json(folder/'output.schema.json',read_json(ROOT/'task_specs/dimensionality_reduction/atac_tfidf_embedding/output.schema.json'))
spec=read_json(ROOT/'task_specs/dimensionality_reduction/atac_tfidf_embedding/spec.json')
spec.update(profile_id='atac_insertion_embedding', contract_id='dimensionality_reduction/atac_insertion_embedding@1.0.0',
            name={'en':'ATAC insertion-count embedding','zh':'ATAC 插入位点计数降维'}, aliases=['ATAC count-to-embedding'],
            goal='Create a finite cell representation from measured fixed-region insertion counts.',
            scope='scATAC/snATAC cells, one declared reference and fixed region set; no feature selection inside adapters.',
            excludes='Already TF-IDF, fragments/read counts, binary accessibility, corrected counts, bulk samples, biological accuracy assessment.')
for key in ('input_schema','parameter_schema','output_schema'):
    spec[key]=spec[key].replace('atac_tfidf_embedding','atac_insertion_embedding')
spec['inputs']=[{'role':'matrix','type':'atac_insertion_counts','cardinality':1,'required':True,
                'format':'h5ad','organization':'cells x regions, explicit layer; sparse preserved',
                'unit':'deduplicated fragment ends overlapping regions; two ends may contribute separately',
                'identity':'unique cell IDs with sample_id; canonical region ID assembly:chrom:start-end'}]
spec['outputs']={'core':{'semantic_type':'embedding','format':'h5ad','fields':['X','obs_names','obs.sample_id','var_names','uns.biopack'],
                       'order':'exact input cell order; dimension_1 ... dimension_K',
                       'units':'method-specific latent coordinates, not normalized accessibility',
                       'range':'finite real values, exactly n_components; no all-zero matrix',
                       'missing':'no missing cells, identities or nonfinite values; no null core coordinates'}}
spec['semantic_constraints']=['Measured raw integer insertion counts; integer appearance alone does not verify the producer declaration.',
 'Request and file metadata must agree; producer/version/source hash record upstream provenance, which is not independently rederived.',
 'Reference, region coordinates, ordered identity hash and unique cell/sample identities checked against content.',
 'All cells and features nonzero; explicit preprocessing required before submission otherwise.',
 'Each adapter declares its original transformation and retains all requested components; methods need not give equal coordinates.',
 'Single-cell observations are not biological replicates; no differential inference or cross-sample peak concatenation.']
spec['allowed_conversions']=['Exact sparse physical conversion with ID preservation', 'Declared original-method weighting/TF-IDF followed by original embedding']
spec['forbidden_conversions']=['Relabel fragments/binary/TF-IDF as insertion counts','Implicit region remapping or feature selection','Dropping first component silently','Calling gene activity measured RNA']
spec['validators']={'input':'biopack.atac_representation:validate_input','output':'biopack.atac_representation:validate_output'}
spec['examples']=[{'path':'examples/atac-insertions/valid.json','expected':'passed','data':'synthetic'},
                  {'path':'examples/atac-insertions/fragment-unit.invalid.json','expected':'E_SCHEMA','data':'synthetic'}]
spec['basis']=['https://www.10xgenomics.com/support/software/cell-ranger-atac/latest/algorithms-overview/algorithms-overview',
              'Signac 1.14.0 source R/preprocessing.R and R/dimension_reduction.R',
              'SnapATAC2 2.8.0 source python/snapatac2/tools/_embedding.py']
spec['validation_gaps']=['Development profile; full lifecycle review and broad independent datasets pending. Runtime evidence recorded separately.']
spec['history']=[{'version':'1.0.0','change':'New insertion-count input; existing TF-IDF and fragment interfaces unchanged'}]
spec['error_codes']=['E_SCHEMA','E_CHECKSUM','E_SEMANTICS','E_ID','E_REGION','E_COORDINATES','E_ASSEMBLY','E_SCALE','E_ZERO_LIBRARY','E_ZERO_FEATURE','E_PARAMETER','E_OUTPUT']
write_json(folder/'spec.json',spec)

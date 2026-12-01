"""Freeze complete real inputs and the original Geneformer V1 workflow."""
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import sys
import yaml

ROOT=Path(__file__).resolve().parents[1]
CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import sha256,write_json
from biopack.validation import validate_inputs


def main():
    case=ROOT/'artifacts/gpb-capability-execution-20261129/geneformer-selection-02'
    case.mkdir(exist_ok=False)
    base=Path('D:/BioPack/gpb-capability-study-20261129')
    data=base/'pretrained-inputs-01';qual=base/'foundation-qualification-01'
    receipt=json.loads((qual/'geneformer-assets.json').read_text())
    resources=[]
    for row in receipt['records']:
        if not row['path'].endswith(('.pkl','.safetensors')) and row['path']!='Geneformer-V1-10M/config.json':
            continue
        path=qual/'geneformer'/row['path']
        assert sha256(path)==row['sha256']
        resources.append(dict(asset_id='geneformer_'+Path(row['path']).stem.replace('-','_'),
                              filename='geneformer/'+row['path'].removeprefix('geneformer/'),
                              url=row['url'],sha256=row['sha256'],
                              license='Official Geneformer repository terms apply; public availability is not a separate redistribution license',
                              compatibility='Official V1-10M and 30M gene dictionaries at '+receipt['commit']))
    assert len(resources)==6
    write_json(case/'verified-assets.json',dict(commit=receipt['commit'],assets=resources,
               upstream='https://huggingface.co/ctheodoris/Geneformer',
               source_receipt=str(qual/'geneformer-source/source-receipt.json'),
               local_source_note='Bounded text snapshot downloaded from immutable official HF URLs; not a locally asserted Git ancestry'))
    cid='dimensionality_reduction/pretrained_rna_representation@1.0.0'
    requests=[r['request'] for r in json.loads((data/'inputs.json').read_text())['datasets']]
    for rp in requests:validate_inputs(json.loads(Path(rp).read_text()),Path(rp).parent)
    goal='''Package one complete fixed pretrained Geneformer V1-10M cell representation workflow using the original TranscriptomeTokenizer and EmbExtractor APIs from the supplied official source snapshot. Preserve all input cells. No training, annotation, perturbation or arbitrary max_ncells subsampling. The current official source has package version 0.1.0; identify source commit 1f7fbae4e469a5f4f1af8c111a529cfe1b3829f5 separately. The pretrained model is the original V1 30M-generation 10M-parameter model, not V2 and not a recreation of the entire historical 2023 environment.
The six verified offline assets belong to the method, not the public request. Register exactly the asset filenames and checksums supplied. Install the original local source package in the isolated environment with its actual import dependencies. Do not try GitHub for this Hugging Face implementation, and do not replace it with an unrelated PyPI package named geneformer. All science must run in containers.
Read the declared raw count layer. Map gene symbols to Ensembl using the official gene_name_id_dict_gc30M, then let the original tokenizer perform Ensembl alias collapsing and filtering. Set n_counts to the total original raw counts per cell BEFORE gene mapping/filtering, and retain explicit object_id from obs_names. Use TranscriptomeTokenizer(custom_attr_name_dict={'object_id':'object_id'},nproc=1,chunk_size=128,model_version='V1',collapse_gene_ids=True,use_h5ad_index=False). Tokenize this one complete h5ad file. V1 uses 2048 ranked genes and no CLS/EOS. Do not manually replace the rank-value encoding or gene-median normalization.
Original V1 constructors resolve geneformer.GENE_MEDIAN_FILE_30M, TOKEN_DICTIONARY_FILE_30M, ENSEMBL_MAPPING_FILE_30M and ENSEMBL_DICTIONARY_FILE_30M at runtime; bind these public module asset constants to the corresponding /assets/geneformer/gene_dictionaries_30m files. This changes only resource locations, not functions or model formulas. Do not require writing installed package directories.
Require CUDA. Set Python random, numpy, torch and torch CUDA seeds from execution.seed and torch.set_num_threads(1). Call EmbExtractor(model_type='Pretrained',num_classes=0,emb_mode='cell',cell_emb_style='mean_pool',filter_data=None,max_ncells=None,emb_layer=-1,emb_label=['object_id'],forward_batch_size=parameters.batch_size,nproc=1,summary_stat=None,model_version='V1'), then extract_embs with /assets/geneformer/Geneformer-V1-10M and the actual tokenized dataset. Restore ORIGINAL cell order using object_id because the native method sorts by sequence length. Preserve the native 256-dimensional mean-pooled representation; no extra normalization.
Output embedding.h5ad using dimensionality_reduction/pretrained_rna_representation@1.0.0. For every source gene record used as membership of the final officially mapped Ensembl ID in the V1 token dictionary; mapped_id is that canonical Ensembl ID when used, empty otherwise. Record native truncation separately; used is not per-cell token inclusion. Save exact asset SHA256 values in uns.biopack.asset_sha256 under checkpoint,configuration,vocabulary,gene_medians,gene_names,gene_aliases. All core output fields and the complete original gene audit are required. The independent original-call script and expected results are withheld.
For a developer-selected prebuild compatibility candidate use torch==2.2.2,numpy==1.26.4,transformers==4.46.0,peft==0.11.1,accelerate==0.34.2,bitsandbytes==0.45.5,datasets==2.19.2,pyarrow==16.1.0,anndata==0.10.8,scanpy==1.10.4,scipy==1.11.4,numba==0.60.0,llvmlite==0.43.0,pandas==2.2.3,huggingface-hub==0.26.2,tokenizers==0.20.3. This is not an author-supplied lock or a tested environment. Other direct/transitive versions chosen for installation must be pinned in generation, but do not falsely label guessed exact versions as immutable source requirements during discovery.'''
    sources=dict(sources=[dict(id='geneformer_official_snapshot',kind='repository',path=str(qual/'geneformer-source'),revision=receipt['commit']),
                          dict(id='verified_geneformer_assets',kind='document',path=str(case/'verified-assets.json'))],
                 goal=goal,target=dict(os='linux',architecture='amd64',device='gpu',offline=True),
                 follow_paper_repositories=False,validation_requests={cid:requests})
    config=yaml.safe_load((case.parent/'scgpt-selection-02/config.yaml').read_text())
    for name,value in [('sources.yaml',sources),('config.yaml',config)]:
        (case/name).write_text(yaml.safe_dump(value,sort_keys=False,allow_unicode=True),encoding='utf8')
    write_json(case/'interfaces.json',config['interfaces'])
    helper=case.parent/'scgpt-selection-02/runtime-helper.json'
    write_json(case/'runtime-helper.json',json.loads(helper.read_text()))
    files={}
    for folder in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (CORE/folder).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.R','.json','.yaml','.yml'):files[str(p)]=sha256(p)
    extra=[Path(__file__),ROOT/'evaluation/run_gpb_capability_geneformer_20261129_v2.py',
           ROOT/'evaluation/gpb_capability_geneformer_reference.py',ROOT/'evaluation/gpb_capability_geneformer_compare.py',
           ROOT/'evaluation/budget_model.py',CORE/'docs/output-semantics.md',case.parent/'cohort.json',
           qual/'geneformer-assets.json',*case.iterdir(),*data.rglob('*'),*(qual/'geneformer-source').rglob('*')]
    for p in extra:
        if p.is_file():files[str(p)]=sha256(p)
    write_json(case/'lock.json',dict(status='frozen_before_generation',created_utc=datetime.now(timezone.utc).isoformat(),
               controller=str(CORE),family='Geneformer',source_commit=receipt['commit'],model='V1-10M',
               files=files,requests=requests,contract_id=cid,
               comparator=dict(rtol=1e-4,atol=1e-5,dimensions=256,identity='all cells in original order',gene_mapping='exact official mapping'),
               interventions=['Developer-qualified official snapshot and assets; prebuild dependency candidate; no prewritten adapter supplied'],
               automatic_unseen_method_claim=False,max_job_wall_seconds=28800,parent_selection='geneformer-selection-01',development_change='Small repository now receives ordinary evidence navigation; no manual API includes, no reference/input/model changes'))
    print('Geneformer case frozen',len(files))


if __name__=='__main__':main()

"""Freeze one real pretrained model workflow before source-to-image generation."""
from pathlib import Path
from datetime import datetime,timezone
import json,os,sys,yaml
ROOT=Path(__file__).resolve().parents[1];CANDIDATE=ROOT/'.development/gpb-0.8.4rc8'
sys.path.insert(0,str(CANDIDATE));os.environ['BIOPACK_ROOT']=str(CANDIDATE)
from biopack.common import sha256,write_json
from biopack.validation import validate_inputs


def main():
    case=ROOT/'artifacts/gpb-capability-execution-20261129/scgpt-selection-02';case.mkdir(exist_ok=False)
    helper=ROOT/'artifacts/gpb-capability-execution-20261129/gpu-helper-03/report.json'
    probe=ROOT/'artifacts/gpb-capability-execution-20261129/gpu-runtime-probe-05/report.json'
    assert json.loads(probe.read_text())['status']=='passed_gpu_transport_only'
    write_json(case/'runtime-helper.json',dict(image_id=json.loads(helper.read_text())['image_id'],build_receipt=str(helper),build_receipt_sha256=sha256(helper),transport_probe=str(probe),transport_probe_sha256=sha256(probe),scope='NVIDIA WSL nested nonroot offline SingularityCE, GPU driver visibility verified; scientific inference pending'))
    data=Path('D:/BioPack/gpb-capability-study-20261129/pretrained-inputs-01');inputs=json.loads((data/'inputs.json').read_text())
    qualification=Path('D:/BioPack/gpb-capability-study-20261129/foundation-qualification-01');assets=json.loads((qualification/'scgpt-assets.json').read_text())
    cid='dimensionality_reduction/pretrained_rna_representation@1.0.0';requests=[r['request'] for r in inputs['datasets']]
    for rp in requests:validate_inputs(json.loads(Path(rp).read_text()),Path(rp).parent)
    resources=[]
    for r in assets['records']:
        p=qualification/'scgpt-whole-human'/r['name'];assert sha256(p)==r['sha256']
        resources.append(dict(asset_id='scgpt_'+r['name'].split('.')[0],filename='scgpt/'+r['name'],url=r['url'],sha256=r['sha256'],license='Public checkpoint from scGPT authors; preserve upstream terms; redistribution not independently licensed by this experiment',compatibility='scGPT v0.2.4 whole-human checkpoint, all three official files used together'))
    write_json(case/'verified-assets.json',dict(official_folder='https://drive.google.com/drive/folders/1oWh_-ZRdhtoGQ2Fw24HP41FgLoomVo-y',assets=resources,source_receipt_sha256=sha256(qualification/'scgpt-assets.json')))
    pins=['scgpt==0.2.4','torch==2.2.2','torchtext==0.17.2','numpy==1.26.4','scanpy==1.9.8','anndata==0.9.2','scipy==1.11.4','numba==0.59.1','llvmlite==0.42.0','pandas==2.2.3','matplotlib==3.8.4','scvi-tools==0.20.3','jax==0.4.23','jaxlib==0.4.23','flax==0.6.11','orbax==0.1.7','orbax-checkpoint==0.2.7','optax==0.1.7','chex==0.1.7','numpyro==0.12.1','mudata==0.2.3','pyro-ppl==1.8.6','pytorch-lightning==1.9.5','torchmetrics==0.11.4','datasets==2.19.2','pyarrow==16.1.0','scib==1.1.5','scikit-misc==0.3.1','wandb==0.16.6','leidenalg==0.10.2','igraph==0.11.9','umap-learn==0.5.6','pynndescent==0.5.12']
    write_json(case/'compatibility-candidate.json',dict(pins=pins,status='developer_selected_before_first_build_not_yet_validated',basis='Official PyPI metadata: torchtext 0.17.2 requires torch 2.2.2; scGPT 0.2.4 requires scvi-tools<1.0 and orbax<0.1.8. Remaining historical ecosystem pins are an explicit compatibility candidate, not an author-supplied lock or measured working environment.'))
    goal='''Package one mainstream scGPT v0.2.4 workflow: fixed whole-human pretrained cell embedding via scgpt.tasks.embed_data. No training, cell annotation, perturbation, alternative checkpoint or arbitrary subsampling. Match dimensionality_reduction/pretrained_rna_representation@1.0.0. The supplied developer asset receipt gives real HTTPS URLs and SHA256 values: register exactly all three scgpt/ assets, and validate them before runtime. No request-specific model fields and no runtime internet.
Use the declared raw count layer as X, preserve all cells, call scgpt.utils.set_seed(execution.seed), torch.set_num_threads(1), then the public embed_data API with gene_col='index', max_length=1200, batch_size=parameters.batch_size, obs_to_save=['sample_id'], device=torch.device('cuda'), use_fast_transformer=False, return_new_adata=False. Require CUDA availability explicitly; no silent CPU fallback. These are documented upstream options; the GPU does not support flash attention. Do not normalize or log before this API: its native vocabulary filtering, tokenization and quantile binning operate on the supplied counts. Preserve actual native results X_scGPT with 512 dimensions as the standard embedding output, in original cell order. Do not patch model internals, change weights, or replace native pooling. Record native unit-normalized CLS pooling, maximum sequence length, truncation behavior and vocabulary losses.
Follow all output fields in the specification. For the per-source-gene audit, used means membership in vocab.json; mapped_id is the same gene symbol used as the vocabulary key, or empty when absent. Record exact checkpoint/configuration/vocabulary hashes in uns.biopack.asset_sha256 using those three key names. The independent original API test is withheld. Supporting native code is permitted but must call the original package. This is a fixed inference workflow; expose it as one method capability.
This development attempt supplies an explicit pre-build compatibility candidate, not the authors' original lock. Preserve these exact direct pins; other required packages must also be pinned by the generated build: '''+', '.join(pins)
    sources=dict(sources=[dict(id='scgpt_024',kind='repository',url='https://github.com/bowang-lab/scGPT',revision='0cd3c73779e93e999789d52b4412e6c23baaa02b'),dict(id='verified_scgpt_assets',kind='document',path=str(case/'verified-assets.json'))],goal=goal,target=dict(os='linux',architecture='amd64',device='gpu',offline=True),follow_paper_repositories=False,validation_requests={cid:requests})
    interfaces=dict(version='1.0.0',mode='defaults',contracts=[],preferred_contracts=[cid]);write_json(case/'interfaces.json',interfaces)
    cfg=dict(model=dict(provider='codex',model='gpt-6-astra',codex_transport='https',max_calls=12,timeout_seconds=600,max_prompt_chars=500000,max_total_input_tokens=600000,max_total_output_tokens=50000,max_wall_seconds=7200),interfaces=interfaces,base_image='biopack/capability-core:c080cf59',environment_reuse='off',shared_images='compatible',python_environment='isolated',max_repairs=3,build_timeout_seconds=3600,minimum_build_free_bytes=4*1024**3,export=True,register=False,sif_builder_image='sha256:12b1b490beaba0ecbd7dc8fdac17af0f9eb5d027a6717af66198b4a0fb83b6d1',sif_tmpfs_mb=8192)
    for name,value in [('sources.yaml',sources),('config.yaml',cfg)]: (case/name).write_text(yaml.safe_dump(value,sort_keys=False,allow_unicode=True),encoding='utf8')
    files={}
    for name in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (CANDIDATE/name).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.R','.json','.yaml','.yml'):files[str(p)]=sha256(p)
    extra=[Path(__file__),ROOT/'evaluation/run_gpb_capability_scgpt_20261129_v2.py',ROOT/'evaluation/gpb_capability_scgpt_reference.py',ROOT/'evaluation/gpb_capability_scgpt_compare.py',ROOT/'evaluation/budget_model.py',ROOT/'artifacts/gpb-prospective-20261129/selection-01/manifest.json',CANDIDATE/'docs/output-semantics.md',case.parent/'cohort.json',helper,probe,*case.iterdir(),*data.rglob('*')]
    for p in extra:
        if p.is_file():files[str(p)]=sha256(p)
    write_json(case/'lock.json',dict(status='frozen_before_generation',created_utc=datetime.now(timezone.utc).isoformat(),controller=str(CANDIDATE),family='scGPT',version='0.2.4',files=files,requests=requests,contract_id=cid,comparator=dict(rtol=1e-4,atol=1e-5,dimensions=512,identity='all input cells in order',vocabulary='exact upstream vocabulary membership'),interventions=['Developer-qualified official assets and exact dependency compatibility candidate; no prewritten adapter supplied'],asset_preparation='Previously downloaded official assets timed separately; pipeline may re-download into isolated method asset directory',device='NVIDIA RTX 2060 6GiB; actual inference not yet run',max_job_wall_seconds=28800,automatic_unseen_method_claim=False))
    print('scGPT case frozen',len(files))

if __name__=='__main__':main()

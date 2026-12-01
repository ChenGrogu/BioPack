"""Prepare one immutable development selection; two full real inputs, no generated adapter."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,json,sys,os,yaml
import h5py
from anndata.io import read_elem
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import sha256,read_json,write_json,require
from biopack.validation import validate_inputs

WNN_GOAL='''Package the single mainstream paired RNA+ATAC WNN workflow of Seurat5.2.1 and Signac1.14.0 from their fixed repositories, using paired_rna_atac_neighborhood. One method/image, from both raw count matrices to native joint wsnn graph, UMAP and graph clusters. Inputs are complete 10x captures; preserve every input cell and explicit RNA/ATAC mapping; never replace insertion counts with binary, gene activity or synthetic data. Align ATAC to RNA via pairs.tsv.
Use sparse dgCMatrix input in R with rownames equal feature IDs, colnames RNA cell IDs. CreateSeuratObject(counts=rna,assay="RNA",min.cells=0,min.features=0); ATAC CreateAssayObject(counts=atac) suffices for matrix-only TFIDF/SVD: no undeclared fragment/motif/annotation asset. future::plan("sequential"); set.seed(execution.seed); BLAS/OMP one worker within CPU cap.
SCTransform(assay="RNA",new.assay.name="SCT",vst.flavor="v2",variable.features.n=n_rna_features,seed.use=seed,verbose=FALSE); RunPCA(assay="SCT",npcs=n_components,seed.use=seed,verbose=FALSE). Set DefaultAssay ATAC; RunTFIDF(method=1,scale.factor=10000,verbose=FALSE); FindTopFeatures(min.cutoff="q0",verbose=FALSE); set.seed(seed); RunSVD(n=n_components,reduction.name="lsi",reduction.key="LSI_",verbose=FALSE).
FindMultiModalNeighbors(reduction.list=list("pca","lsi"),dims.list=list(1:n_components,2:n_components),k.nn=n_neighbors,knn.range=200,modality.weight.name=c("RNA.weight","ATAC.weight"),verbose=FALSE); RunUMAP(nn.name="weighted.nn",reduction.name="wnn.umap",reduction.key="wnnUMAP_",min.dist=umap_min_dist,seed.use=seed,n.epochs=500,verbose=FALSE); FindClusters(graph.name="wsnn",resolution=clustering_resolution,algorithm=3,random.seed=seed,verbose=FALSE). Other native defaults unchanged. Record native SCT feature filtering/selection and densification of selected RNA residuals; never densify the full ATAC matrix.
Core joint_graph.h5ad X is original sparse wsnn, axes in original RNA order; preserve native clusters, explicit rna_id/atac_id/sample_id and pairing declaration; obsm.joint_umap is native wnn.umap. In the same file supplement obs.rna_weight from RNA.weight, obsm.pca and obsm.lsi, and uns.biopack with required semantic and input SHA256 fields. Also selected_rna_features.txt and selected_atac_features.txt list native VariableFeatures for SCT/ATAC in original selected order, one feature ID per line. Keep a native sessionInfo receipt. Do not introduce new user-required resources or default settings; get all public parameter values from the request.
Base is a separately measured reused environment, with effective Seurat5.2.1+Signac1.14.0 (R_LIBS_USER deliberately selects system site library). Do not reinstall or silently change the R packages. R version spelling 1.1-6 and1.1.6 is semantically equivalent. This is developer-prepared environment qualification, not an unseen-from-scratch automatic success. All independent reference scripts/results are withheld.'''

DEEP_GOAL='''Package one complete mainstream deepTools3.5.6 bamCoverage workflow, fixed repository version, using genomic_coverage/bulk_paired_read_bins. Input already contains all producer-filtered proper paired primary mapped nuclear reads from a complete ENCODE BAM. signal_unit aligned_read means both mates counted separately in fixed bins. No fragment extension, Tn5 shift, smoothing, centering, normalization or further MAPQ/duplicate filtering. Keep complete declared chromosomes, zeros and terminal bins. Parameters: bin_size, normalization none, extend_reads false, tn5_shift not_applied.
Run original bamCoverage CLI with --binSize from request, --numberOfProcessors=execution.cpus, --normalizeUsing None --samFlagInclude 3 --samFlagExclude 3844, and --outFileFormat bedgraph. Filters exactly preserve producer-valid input flags. Never enable --extendReads, --skipNonCoveredRegions, --Offset or --MNase. No algorithm rewrite. The interface does not require a supplied BAI: symlink the read-only BAM into writable work and create an index using original pysam.index there. Do not write beside the read-only input.
Keep original native bedGraph as a supplementary result and map its declared chromosomes to standard coverage.tsv (sample_id,chrom,start,end,value,unit,assembly) with aligned_read_overlap_per_bin units, lexical chromosome order, coordinate-sorted complete coverage. Unknown header contigs may only be omitted when outside the declared included_chromosomes and all their read coverage is zero; record the rule. Adjacent equal-value bins may be merged as native output does. No dense genome matrix is needed. Record reference sizes provenance and exact command.
The supplied base has separately qualified original deepTools environment and a measured native Python binding. Use its explicit native executable for upstream CLI and index creation, preserving its installed versions; the controller bridge is separate. Source and validation request versions are fixed. Environment qualification/dependency installation was developer-assisted, not an unseen from-scratch automatic success. Independent reference and comparator are withheld.'''

def main():
    p=argparse.ArgumentParser();p.add_argument('--method',choices=['wnn','deeptools'],required=True);kind=p.parse_args().method
    case=ROOT/f'artifacts/gpb-capability-execution-20261130/{kind}-selection-01';case.mkdir(exist_ok=False)
    inputs=Path(f'D:/BioPack/gpb-capability-study-20261130/{kind}-requests-01');inputs.mkdir(exist_ok=False)
    envdir=Path(f'D:/BioPack/gpb-capability-study-20261130/{kind}-environment-03');env=read_json(envdir/'report.json');require(env['status']=='passed_environment_only','E_ENVIRONMENT','Original environment not qualified')
    write_json(case/'environment-evidence.json',dict(qualification=env,software_inventory=read_json(envdir/'software-inventory.json'),scope='Measured environment reuse, not scientific results'))
    requests=[];data_files={};records=[]
    cid='multimodal_integration/paired_rna_atac_neighborhood@1.0.0' if kind=='wnn' else 'genomic_coverage/bulk_paired_read_bins@1.0.0'
    if kind=='wnn':
        for capture in ('10k_PBMC_Multiome_nextgem_Chromium_X','pbmc_granulocyte_sorted_10k'):
            folder=Path('D:/BioPack/formal-study-20261125/multiome-data-02')/capture;meta=read_json(folder/'modalities.json');receipt=read_json(folder/'preparation.json')
            with h5py.File(folder/'atac_insertions.h5ad') as f:atac=read_elem(f['uns/biopack'])
            meta['atac']=dict(atac,path='atac_insertions.h5ad',format='h5ad',layer='X',sha256=receipt['outputs']['atac_insertions.h5ad'])
            for d in meta.values():d['path']=(folder/d['path']).as_posix();data_files[d['path']]=d['sha256']
            req=dict(protocol_version='1.0.0',contract_id=cid,inputs=meta,parameters=dict(n_components=50,n_rna_features=3000,n_neighbors=20,clustering_resolution=.8,umap_min_dist=.3),execution=dict(seed=17,cpus=4,memory_mb=16384,timeout_seconds=3600,network=False))
            path=inputs/(capture+'.json');write_json(path,req);validate_inputs(req,path.parent);requests.append(str(path));records.append(dict(dataset=capture,shape=receipt['retained_cells_genes_peaks'],preparation=str(folder/'preparation.json'),preparation_sha256=sha256(folder/'preparation.json')))
        sources=[dict(id='seurat_521',kind='repository',url='https://github.com/satijalab/seurat',revision='5c0a2665e26e6e0b1b2527a823b526d15d76d5a3'),dict(id='signac_1140',kind='repository',url='https://github.com/stuart-lab/signac',revision='1.14.0')]
        goal=WNN_GOAL;version='Seurat5.2.1/Signac1.14.0'
    else:
        for name in ('ENCFF415FEC','ENCFF128WZG'):
            original=Path('D:/BioPack/formal-study-20261125/bulk-atac-requests-02')/(name+'.json');req=read_json(original)
            req['contract_id']=cid;req['inputs']['alignment']['signal_unit']='aligned_read'
            for d in req['inputs'].values():d['path']=Path(d['path']).as_posix();data_files[d['path']]=d['sha256']
            req['parameters']=dict(bin_size=100,normalization='none',extend_reads=False,tn5_shift='not_applied')
            path=inputs/(name+'.json');write_json(path,req);validate_inputs(req,path.parent);requests.append(str(path));records.append(dict(dataset=name,sample=req['inputs']['alignment']['sample_id'],bytes=Path(req['inputs']['alignment']['path']).stat().st_size,source_request=str(original),source_request_sha256=sha256(original)))
        sources=[dict(id='deeptools_356',kind='repository',url='https://github.com/deeptools/deepTools',revision='ea0f68bb4a1587d713dacb3791861308751ef7d0')];goal=DEEP_GOAL;version='3.5.6'
    sources.append(dict(id='measured_environment',kind='document',path=str(case/'environment-evidence.json')))
    manifest=dict(sources=sources,goal=goal,target=dict(os='linux',architecture='amd64',device='cpu',offline=True),follow_paper_repositories=False,validation_requests={cid:requests})
    cfg=yaml.safe_load((ROOT/'artifacts/gpb-capability-execution-20261129/squidpy-selection-02/config.yaml').read_text())
    cfg.update(interfaces=dict(version='1.0.0',mode='defaults',contracts=[],preferred_contracts=[cid]),base_image=env['image_id'],python_environment='inherited',shared_images='off',environment_reuse='off')
    cfg['sif_builder_image']='sha256:18185bd3c60389a9a94d58e67356857a540be6388cb58e843faaf3b190ad3591'
    if kind=='deeptools':cfg['native_python_executable']='/opt/deeptools/bin/python'
    for n,v in [('sources.yaml',manifest),('config.yaml',cfg)]:(case/n).write_text(yaml.safe_dump(v,sort_keys=False),encoding='utf8')
    write_json(case/'interfaces.json',cfg['interfaces']);write_json(case/'inputs.json',records)
    files={}
    for name in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for f in (CORE/name).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix in ('.py','.R','.json','.yaml','.yml'):files[str(f)]=sha256(f)
    refs=[ROOT/f'evaluation/gpb_capability_{kind}_reference.py',ROOT/f'evaluation/gpb_capability_{kind}_compare.py']
    if kind=='wnn':refs.append(ROOT/'evaluation/gpb_capability_wnn_reference.R')
    extra=[Path(__file__),ROOT/'evaluation/run_remaining_capability_20261130.py',ROOT/'evaluation/budget_model.py',CORE/'docs/output-semantics.md',ROOT/'artifacts/gpb-capability-execution-20261129/cohort-six-groups-v3.json',*refs,*case.iterdir(),*inputs.iterdir()]
    for f in extra:
        if f.is_file():files[str(f)]=sha256(f)
    write_json(case/'lock.json',dict(status='frozen_before_generation',created_utc=datetime.now(timezone.utc).isoformat(),family=kind,version=version,controller=str(CORE),contract_id=cid,requests=requests,files=files,input_checksums=data_files,reference_scripts=list(map(str,refs)),base_image_id=env['image_id'],runtimes=['docker','singularity_helper'],preparation='Developer-defined shared interface, native comparison and reused qualified environment; no supplied adapter or algorithm change',automatic_unseen_method_claim=False,manual_adapter_edits_allowed=False))
    print('frozen',kind,len(files),flush=True)

if __name__=='__main__':main()

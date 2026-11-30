"""Add complete datasets using unchanged delivered methods and common readers."""
import argparse
import os
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import freeze, execute, verify_files

STUDY=Path('D:/BioPack/formal-study-20261125')
SELECTION=STUDY/'arena-added-selection-01'


def prepare():
    SELECTION.mkdir(exist_ok=False)
    methods=[]; metrics={}; evidence=[]
    for name in ('annotation-sif-selection-01', 'bulk-sif-selection-01', 'atac-extra-sif-selection-02'):
        original=STUDY/name; plan=read_json(original/'manifest.json'); old=read_json(original/'lock.json')
        for m in old['methods']: verify_files(m['files'])
        methods.extend(plan['methods']); metrics.update(plan['metrics'])
        evidence.append(dict(selection=str(original), manifest_sha256=sha256(original/'manifest.json'),
            lock_sha256=sha256(original/'lock.json'), same_images_and_method_records=True))
    added=STUDY/'added-arena-inputs-02'
    ds=[('baron_added_donor_4', 'cell_annotation/reference_transfer@2.0.0',
         STUDY/'annotation-data-02/method-inputs/baron_added_donor_4/request.json',
         STUDY/'annotation-data-02/preparation.json', 'Baron_2016_same_study_added_donor_4'),
        ('mammary_basal_6', 'differential_expression/bulk_design_counts@1.0.0',
         added/'bulk/mammary_basal_6/request.json', added/'bulk/mammary_basal_6/preparation.json',
         'GSE60450_same_study_added_basal_compartment'),
        ('atac_pbmc_10246', 'dimensionality_reduction/atac_binary_embedding@1.0.0',
         added/'atac_pbmc_10246/request.json', added/'atac_pbmc_10246/preparation.json',
         '10x_ATACv2_Chromium_Controller_complete_capture')]
    datasets=[dict(id=n, contract_id=cid, request=str(req), preparation_receipt=str(receipt), cohort=cohort, phase='added_dataset')
              for n,cid,req,receipt,cohort in ds]
    code=SELECTION/'reference';code.mkdir()
    for name in ('annotation_native_full.py','annotation_native_full.R','singler_compare.py','scmap_compare.py',
                 'bulk_design_original.py','bulk_design_original.R',
                 'atac_reference_signac.py','atac_reference_signac.R','atac_reference_snap_canonical.py','atac_compare.py'):
        shutil.copyfile(ROOT/'evaluation'/name, code/name)
    protocol=dict(selection_fixed_before_run=True, metrics_fixed_before_run=True, data_kind='published_real_data',
        limits=dict(cpus=4,memory_mb=12288,timeout_seconds=3600),
        previous_components=evidence, added_requests={str(p):sha256(p) for _,_,p,_,_ in ds},
        reference_files={str(p):sha256(p) for p in code.iterdir()},
        dispatcher_and_shared_readers={str(p):sha256(p) for p in (ROOT/'biopack/study.py', ROOT/'biopack/execution.py', ROOT/'biopack/annotation_evaluation.py', ROOT/'biopack/arena_metrics.py')},
        tolerances=dict(annotation_rtol=1e-10, annotation_atol=1e-12, bulk_rtol=1e-6,bulk_atol=1e-8,atac_normalized_gram=1e-5),
        limitations=['Developer-authored methods; not heldout automatic onboarding or human expert time.',
            'Baron donor4 is separate from reference donors1-3 but from the same study.',
            'Mammary basal samples are a new compartment of the existing GSE60450 study, not an independent study.',
            'The whole ATAC capture has no independently verified truth labels; no accuracy/ARI ranking is claimed.',
            'Published author cell labels are evaluation evidence, not complete biological truth.',
            'All requests and data are byte-identical across the two methods and runtimes within each interface.',
            'Native SingularityCE runs inside a non-root offline Linux helper, not direct HPC validation.',
            'Seed17 dataset-addition phase only; predeclared stochastic-seed sensitivity is a separate phase.'])
    write_json(SELECTION/'protocol.json',protocol)
    manifest=dict(study_id='three_arenas_added_full_datasets_01',stage='development_full_scale',protocol=str(SELECTION/'protocol.json'),
        methods=methods,datasets=datasets,metrics=metrics,runtimes=[dict(id='docker',backend='docker',helper_image=None),
            dict(id='singularity-helper',backend='singularity',helper_image='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')])
    write_json(SELECTION/'manifest.json',manifest);print(freeze(SELECTION/'manifest.json',SELECTION/'lock.json'),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args()
    if a.stage=='prepare':prepare()
    else:
        os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
        print(execute(SELECTION/'lock.json',STUDY/'arena-added-analysis-01'),flush=True)

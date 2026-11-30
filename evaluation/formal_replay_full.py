"""Replay accepted full-data analyses as native SIF; reuse independent fits."""
import argparse
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from biopack.common import read_json,write_json,sha256,require
from biopack.study import freeze,execute,verify_files
from singler_compare import compare as single_compare
from scmap_compare import compare as scmap_compare

ROOT=Path('D:/BioPack/formal-study-20261125')
GROUPS={'bulk':('bulk-selection-02','bulk-references-01','bulk-shared-images-01'),
        'annotation':('annotation-selection-02','annotation-references-02','scrna-shared-images-02')}


def main(group,attempt):
    select,references,images=map(lambda n:ROOT/n,GROUPS[group]);original=read_json(select/'lock.json');verify_files(original['files'])
    ref=read_json(references/'report.json');require(ref['status']=='passed','E_REFERENCE','Independent original fits must first pass')
    setup=ROOT/f'{group}-sif-selection-{attempt:02d}';setup.mkdir(exist_ok=False)
    plan=read_json(select/'manifest.json');plan['study_id']+=f'_sif_{attempt:02d}'
    proto=read_json(select/'protocol.json');proto.update(reference_report_sha256=sha256(references/'report.json'),
        replay_driver_sha256=sha256(__file__),independent_fit_count_increment=0,
        runtime_scope='Native SingularityCE 4.6.0 in non-root offline Docker Linux helper; not direct host/HPC')
    frozen_references={str(references/'report.json'):sha256(references/'report.json')}
    for row in ref['runs']:
        comparison=row['comparison'];out=Path(row['output'])
        hashes=comparison['reference_sha256']
        if isinstance(hashes,dict):frozen_references.update({str(out/name):digest for name,digest in hashes.items()})
        else:frozen_references[str(out/'reference.tsv')]=hashes
    proto['reference_files_for_replay']=frozen_references;write_json(setup/'protocol.json',proto);plan['protocol']=str(setup/'protocol.json')
    for method in plan['methods']:
        method.update(sif=str(images/'image.sif'),oci_archive=str(images/'image.docker.tar'),conversion_receipt=str(images/'image-artifacts.json'))
    plan['runtimes']=[dict(id='singularity-helper',backend='singularity',helper_image='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')]
    write_json(setup/'manifest.json',plan);freeze(setup/'manifest.json',setup/'lock.json')
    out=ROOT/f'{group}-sif-analysis-{attempt:02d}';os.environ['BIOPACK_JOB_ROOT']=str(ROOT/'runtime-jobs')
    execute(setup/'lock.json',out);report=read_json(out/'report.json');rows=[]
    for actual in report['runs']:
        row=dict(dataset=actual['dataset'],method=actual['method'],status='not_run',independent_fit_count_increment=0)
        try:
            verify_files(frozen_references);require(actual['status']=='passed','E_UPSTREAM','SIF output unavailable')
            expected=next(x for x in ref['runs'] if x['dataset']==actual['dataset'] and x['method']==actual['method'])
            path=Path(expected['output']);candidate=Path(actual['output'])
            if group=='annotation':row['comparison']=(single_compare if actual['method'].startswith('singler') else scmap_compare)(candidate,path)
            else:
                b=pd.read_csv(path/'reference.tsv',sep='\t',index_col=0);b.index=b.index.astype(str)
                result=read_json(candidate/'result.json');a=pd.read_csv(candidate/result['outputs']['core']['path'],sep='\t',dtype={'feature_id':str}).set_index('feature_id')
                columns={'effect':'log2FoldChange','statistic':'stat','pvalue':'pvalue','padj':'padj'} if actual['method'].startswith('pydeseq2') else {'effect':'logFC','statistic':'F','pvalue':'PValue','padj':'FDR'}
                np.testing.assert_array_equal(a.index,b.index)
                for public,native in columns.items():np.testing.assert_allclose(a[public],b[native],rtol=1e-6,atol=1e-8,equal_nan=True)
                np.testing.assert_array_equal(a.test_status,np.where(b[columns['padj']].notna(),'tested','filtered_or_unestimable'))
                row['comparison']=dict(status='passed',rtol=1e-6,atol=1e-8,reference_sha256=sha256(path/'reference.tsv'))
            row['status']='passed'
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        rows.append(row)
    write_json(out/'fidelity.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,
        independent_fit_count_increment=0,direct_host_hpc='not_run',reference_report_sha256=sha256(references/'report.json')))
    print(group,'SIF reference comparisons',sum(x['status']=='passed' for x in rows),'/',len(rows),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('group',choices=GROUPS);p.add_argument('--attempt',type=int,default=1);a=p.parse_args();main(a.group,a.attempt)

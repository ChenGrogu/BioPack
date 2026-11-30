"""Replay frozen full-data requests in native SIF via an identified Linux helper."""
import argparse
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack import process
from biopack.arena import archive_source_ids
from biopack.execution import run
from atac_compare import compare


def main(attempt):
    study=Path('D:/BioPack/formal-study-20261125');protocol=read_json(study/'calibration-protocol-01.json')
    ref=read_json(study/'calibration-references-01/report.json');require(ref['status']=='passed','E_REFERENCE','Original references must pass before replay')
    dest=study/f'calibration-sif-{attempt:02d}';dest.mkdir(exist_ok=False)
    helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'
    locations={'atac':ROOT/'artifacts/arena-atac-20261125/delivery','rna':Path('D:/BioPack/arena-airway-20261125/images')}
    receipts={'atac':read_json(locations['atac']/'signac.bundle.json')['artifacts'],'rna':read_json(ROOT/'artifacts/arena-airway-20261125/image-artifacts.json')}
    artifacts={}
    for name,folder in locations.items():
        archive=folder/'image.docker.tar';sif=folder/'image.sif';receipt=receipts[name]
        require(sha256(archive)==receipt['docker_archive']['sha256'] and sha256(sif)==receipt['sif']['sha256'],'E_CHECKSUM','Image artifacts changed')
        _,identities=archive_source_ids(archive);artifacts[name]={'sif':str(sif),'sif_sha256':sha256(sif),'oci_identities':sorted(identities)}
    write_json(dest/'protocol.json',{'source_protocol_sha256':sha256(study/'calibration-protocol-01.json'),'reference_report_sha256':sha256(study/'calibration-references-01/report.json'),'driver_sha256':sha256(__file__),'helper_image':helper,'artifacts':artifacts,'scope':'Native SingularityCE 4.6.0 in nonroot offline Linux Docker helper, not direct host/HPC'})
    os.environ['BIOPACK_JOB_ROOT']=str(study/'runtime-jobs');rows=[]
    with process.runtime_session():
        for case in protocol['runs']:
            tool=case['tool']['tool_id'];out=dest/case['dataset']/tool;start=time.monotonic()
            row={'dataset':case['dataset'],'tool':tool,'runtime':'singularity','request_sha256':case['request_sha256'],'status':'not_run','output':str(out)}
            try:
                for path,expected in protocol['files'].items():require(sha256(path)==expected,'E_FROZEN',path)
                key='rna' if case['dataset']=='airway' else 'atac';images=artifacts[key]
                require(case['image'] in images['oci_identities'],'E_IMAGE','Wrong SIF original image')
                result=run(tool,case['request'],out,'singularity',image=images['sif'],tool_record=case['tool'],runtime_helper=helper)
                row.update(status=result['status'],errors=result.get('errors',[]));require(result['status']=='passed','E_EXECUTION','SIF analysis failed')
                reference=next(r for r in ref['runs'] if r['tool']==tool and r['dataset']==case['dataset'])
                path=Path(reference['output'])/'reference.tsv';require(sha256(path)==reference['reference_sha256'],'E_CHECKSUM','Reference changed')
                if key=='atac':row['comparison']=compare(out,path.parent)
                else:
                    expected=pd.read_csv(path,sep='\t',index_col=0);actual=pd.read_csv(out/result['outputs']['core']['path'],sep='\t',index_col='feature_id')
                    np.testing.assert_array_equal(actual.index,expected.index)
                    columns={'effect':'log2FoldChange','statistic':'stat','pvalue':'pvalue','padj':'padj'} if tool=='pydeseq2-rna-paired' else {'effect':'logFC','statistic':'F','pvalue':'PValue','padj':'FDR'}
                    for public,native in columns.items():np.testing.assert_allclose(actual[public],expected[native],rtol=1e-6,atol=1e-8,equal_nan=True)
                    np.testing.assert_array_equal(actual.test_status,np.where(expected[columns['padj']].notna(),'tested','filtered_or_unestimable'))
                    row['comparison']={'status':'passed','rtol':1e-6,'atol':1e-8}
                row['comparison']['reference_sha256']=sha256(path);row['comparison']['independent_fit_count_increment']=0
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(dest/'report.json',dict(status='running',runs=rows,planned=len(protocol['runs'])))
            print(case['dataset'],tool,row['status'],round(row['elapsed_seconds'],1),flush=True)
    write_json(dest/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,planned=len(protocol['runs']),formal_heldout=False,direct_host_sif='not_run'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);main(p.parse_args().attempt)

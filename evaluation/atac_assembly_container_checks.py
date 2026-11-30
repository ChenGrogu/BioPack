"""Synthetic schema/identity checks only, never manuscript analysis evidence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import pandas as pd
from scipy import sparse
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.validation import validate_inputs
from evaluation import native_container


def main():
    root=ROOT/'artifacts/formal-recovery-20261126';out=root/'atac-assembly-container-checks-01';out.mkdir(exist_ok=False)
    inp=out/'inputs';inp.mkdir();samples=[]
    schema=read_json(ROOT/'data_types/bulk_atac_paired_region_counts.schema.json')
    meta={k:v['const'] for k,v in schema['properties'].items() if 'const' in v and k not in ('format','axis')}
    meta.update(species='Homo sapiens',assembly='GRCh38',feature_version='unit-test',region_set_version='unit-test')
    for i in range(4):
        name='sample'+str(i);obs=pd.DataFrame(dict(sample_id=[name],biological_replicate_id=['bio'+str(i)]),index=[name])
        var=pd.DataFrame(dict(chrom=['chr1','chr2','chrX'],start=[0,10,20],end=[10,20,30]),index=['r1','r2','rX'])
        obj=ad.AnnData(X=None,obs=obs,var=var);obj.layers['counts']=sparse.csr_matrix([[i+1,i+2,i+3]])
        obj.uns['biopack']=meta;path=inp/(name+'.h5ad');obj.write_h5ad(path)
        samples.append(dict(container_path='/inputs/'+path.name,sha256=sha256(path),metadata=dict(sample_id=name,
            biological_replicate_id='bio'+str(i),source_unit_id='culture'+str(i),replicate_type='independent_biological_culture',
            condition='GM12878' if i<2 else 'K562',source_accession='unit'+str(i),source_evidence_status='user_declared',source_evidence_version='unit-test')))
    manifest=out/'manifest.json';write_json(manifest,dict(samples=samples))
    image=read_json(root/'bulk-atac-chain-build-03/report.json')['image_id']
    record=dict(status='running',scope='Synthetic container software boundary checks;0 real-data analyses,0 scientific original-method fits',runs=[])
    write_json(out/'report.json',record)
    with process.runtime_session():
        for name,expected in [('aligned',0),('mismatched_sample',1)]:
            if name=='mismatched_sample':
                samples[0]['metadata']['sample_id']='wrong';manifest=out/'mismatch.json';write_json(manifest,dict(samples=samples))
            dest=out/name;dest.mkdir();row=dict(case=name,status='running');record['runs'].append(row)
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','1','--memory','1024m',
                 '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=64m']
            for source,target,ro in [(inp,'/inputs',True),(manifest,'/manifest.json',True),(ROOT/'evaluation/atac_full_matrix_assemble.py','/code.py',True),(dest,'/outputs',False)]:
                cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
            cmd+=['--entrypoint','python',image,'/code.py','/manifest.json','/outputs']
            with (out/(name+'.log')).open('w',encoding='utf8') as log:r=native_container.run(cmd,log,60,row)
            row['returncode']=r.returncode
            require((r.returncode==0)==(expected==0),'E_SOFTWARE_TEST','Unexpected assembly boundary outcome')
            if expected==0:
                for view in ('all_nuclear','all_autosomes'):
                    p=dest/view/'request.json';_,loaded=validate_inputs(read_json(p),p.parent)
                    require(loaded['matrix'][0].shape==(4,3 if view=='all_nuclear' else 2),'E_SOFTWARE_TEST','Unexpected matrix view dimensions')
                    require(loaded['matrix'][0].obs.source_unit_id.is_unique,'E_SOFTWARE_TEST','Culture identity lost')
            else:require(not (dest/'receipt.json').exists(),'E_SOFTWARE_TEST','Invalid identity must not produce success receipt')
            row['status']='passed';write_json(out/'report.json',record)
    record['status']='passed_software_checks_only';write_json(out/'report.json',record);print(record['status'])


if __name__=='__main__':main()

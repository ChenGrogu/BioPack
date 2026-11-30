"""One reusable native CLI/R/Python image, three declared ATAC capabilities.

Developer adaptation, not an automatic heldout method; no peak caller adapter.
Only explicit source files enter the context. Existing images remain untouched.
"""
from pathlib import Path
import json
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125')
    out=ROOT/'artifacts/formal-recovery-20261126/bulk-atac-chain-build-03';out.mkdir(exist_ok=False)
    ctx=out/'context';ctx.mkdir()
    parent=read_json(study/'bulk-atac-environment-build-01/receipt.json')
    require(parent['status']=='passed','E_BUILD','Measured CLI environment required')
    # Explicit install locations; no recursive controller/user-state inclusion.
    pairs={
        'biopack/region_design.py':'/opt/biopack/biopack/region_design.py',
        'biopack/atac_region_counts.py':'/opt/biopack/biopack/atac_region_counts.py',
        'biopack/atac_bam.py':'/opt/biopack/biopack/atac_bam.py',
        'biopack/bulk_design.py':'/opt/biopack/biopack/bulk_design.py',
        'adapters/featurecounts/adapter.py':'/opt/biopack/featurecounts_adapter.py',
        'adapters/bulk_design/adapter.py':'/opt/biopack/bulk_design_adapter.py',
        'adapters/bulk_design/edger.R':'/opt/biopack/helpers/bulk_design_edger.R',
        'data_types/bulk_atac_paired_region_counts.schema.json':'/opt/biopack/data_types/bulk_atac_paired_region_counts.schema.json'}
    base_tag='biopack/formal-bulk-atac-native-base:20261126'
    docker=['FROM '+base_tag]
    for i,(source,target) in enumerate(pairs.items()):
        name=f'file{i}'+Path(source).suffix;shutil.copyfile(ROOT/source,ctx/name);docker.append('COPY '+name+' '+target)
    for task,profile in [('region_quantification','bulk_paired_fragment_overlaps'),('differential_accessibility','biological_region_counts')]:
        shutil.copytree(ROOT/'task_specs'/task/profile,ctx/profile)
        docker.append(f'COPY {profile} /opt/biopack/task_specs/{task}/{profile}')
    tools=[]
    for old in read_json(study/'bulk-shared-build-01/tools.json')['tools']:
        new=dict(old);new.update(tool_id=old['tool_id'].replace('rna-design','atac-biological'),
            contract_id='differential_accessibility/biological_region_counts@1.0.0',adapter_version='0.1.0')
        new.pop('adapter_auxiliary_files',None)
        if old['package']=='edgeR':new['adapter_auxiliary_files']=['helpers/bulk_design_edger.R']
        tools.append(new)
    tools.append(dict(tool_id='featurecounts-atac-paired',contract_id='region_quantification/bulk_paired_fragment_overlaps@1.0.0',
        adapter='featurecounts_adapter:run',adapter_version='0.1.0',package='biopack',version='2.0.8',
        original_package=dict(name='subread',version='2.0.8',platform='native_CLI',version_verification='featureCounts -v asserted in adapter'),
        original_entrypoint='featureCounts -p --countReadPairs -F SAF',
        source=dict(url='https://sources.debian.org/src/subread/2.0.8%2Bdfsg-1/',version='2.0.8+dfsg-1',
                    measured_inventory_sha256=sha256(study/'bulk-atac-environment-build-01/dpkg.tsv')),
        status='adapted_not_validated',origin='developer_authored_upstream_adapter',assets=[],image=None,sif=None,
        runtime_validation=dict(docker='not_run',apptainer='not_run',singularity='not_run')))
    write_json(ctx/'registry.json',dict(tools=tools));write_json(out/'tools.json',dict(tools=tools))
    docker.append('COPY registry.json /opt/biopack/tools/registry.json')
    (ctx/'Dockerfile').write_text('\n'.join(docker)+'\n',encoding='utf8')
    write_json(out/'context-manifest.json',{str(p.relative_to(ctx)):sha256(p) for p in ctx.rglob('*') if p.is_file()})
    record=dict(status='building',parent_image_id=parent['image_id'],driver_sha256=sha256(__file__),
        context_manifest_sha256=sha256(out/'context-manifest.json'),model_calls=0,algorithm_modified=False,
        capabilities=3,shared_images=1,actual_analysis='not_run',original_comparison='not_run',formal_heldout=False)
    write_json(out/'report.json',record);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',parent['image_id'],base_tag],check=True,timeout=30)
            measured=json.loads(process.check_output(['docker','inspect',base_tag],text=True))[0]['Id']
            require(measured==parent['image_id'],'E_IMAGE','Locally pinned parent alias differs')
            record['verified_parent_alias']=base_tag
            tag='biopack/formal-bulk-atac-chain:20261126-a03'
            command=['docker','build','--network','none','--progress','plain','-t',tag,str(ctx)]
            with (out/'build.log').open('w',encoding='utf8') as log:
                result=process.run(command,stdout=log,stderr=process.STDOUT,timeout=300)
            record.update(command=command,returncode=result.returncode)
            require(result.returncode==0,'E_BUILD','Inspect actual offline build log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0]
            record.update(status='passed',image_id=info['Id'],image_tag=tag,image_size_bytes=info['Size'])
    except Exception as exc:record.update(status='failed',error=str(exc),code=getattr(exc,'code','E_BUILD'))
    record['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()

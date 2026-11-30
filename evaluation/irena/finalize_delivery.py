"""Collect actual evidence and register the manually integrated development workflow."""
import copy,os,shutil
from pathlib import Path
import yaml
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.delivery import prepare_delivery
from biopack.registry import register_bundle

root=Path(__file__).resolve().parents[2];delivery=root/'artifacts/irena-delivery'
stages=('trajectory','modules','grn','refinement','module_network')
build=read_json(root/'artifacts/irena-runtime-02/build.json')
artifacts=read_json(delivery/'artifacts.json')
comparison=read_json(root/'artifacts/irena-reference-comparison.json')
require(all(c['status']=='passed' for c in comparison['cases']),'E_FIDELITY','Independent reference did not pass')
runtime_records=[]
for runtime in ('apptainer','singularity'):
    for stage in stages:
        base=root/f'artifacts/irena-{runtime}-01'/stage
        result=read_json(base/'result.json');original=read_json(root/'artifacts/irena-workflow-docker-01'/stage/'result/result.json')
        prov=read_json(base/'provenance.json');request=root/'artifacts/irena-workflow-docker-01'/stage/'request.json'
        require(result['status']=='passed','E_RUNTIME','Native execution failed')
        require(prov['request_sha256']==sha256(request),'E_FIDELITY','Requests differ')
        require(result['outputs']['core']['sha256']==original['outputs']['core']['sha256'],'E_FIDELITY','Runtime core output differs')
        runtime_records.append({'runtime':runtime,'stage':stage,'status':'passed','request_sha256':sha256(request),'core_sha256':result['outputs']['core']['sha256'],'runtime_version':prov['runtime_version'],'runtime_scope':prov['runtime_scope'],'elapsed_seconds':prov['runtime_elapsed_seconds'],'provenance':str((base/'provenance.json').relative_to(root))})
    artifacts['sif']['execution'][runtime]='passed'
write_json(delivery/'artifacts.json',artifacts)
registry=read_json(root/'tools/registry.json')
records=[t for t in registry['tools'] if t['tool_id'].startswith('irena-')]
if not records: records=read_json(root/'tools/irena-capabilities.json')['tools']
require(len(records)==5,'E_TOOL','Expected five fixed capabilities')
write_json(root/'tools/irena-capabilities.json',{'tools':records})
generation={'mode':'manual_developer_integration','automatic_unseen_method_success':False,
            'manual_interventions':['Four new draft scientific profiles and five fixed upstream bridges authored by developer',
            'R dependency environment resolved; upstream igraph pinned to 1.6.0 to retain Monocle nei API',
            'Gene-to-module assignment projection follows upstream quick-start2; original statistical functions unchanged',
            'SIF conversion scratch increased from 4 to 8 GiB after recorded disk exhaustion',
            'Comparison harness explicitly handles previously specified nonfinite-log-score JSON null mapping; original tolerance unchanged'],
            'source_commit':build['source_commit'],'model_calls_for_this_manual_integration':0,'model_cost':None}
bundles=[]
for stage in stages:
    request=read_json(root/'examples/irena'/(stage+'.json'))
    tool=copy.deepcopy(next(t for t in records if t['contract_id']==request['contract_id']))
    tool.update(status='development_verified',image=build['image_id'],runtime_validation={'docker':'passed','apptainer':'passed','singularity':'passed'})
    tool['scope_restrictions']=['Real PBMC development subset, not original paper data','Motif refinement assets limited to Homo sapiens GRCh38 chr20','Selected unchanged upstream functions, not every IReNA function or complete optional R package installation']
    tool['embedded_assets']={'reference':{'assembly':'GRCh38','coverage':['chr20'],'sha256':build['assets']['chr20.fa'],'source':'https://hgdownload.soe.ucsc.edu/goldenPath/hg38/chromosomes/chr20.fa.gz'},'motifs':{'version':'upstream bundled TRANSFAC 201803','files':{k:v for k,v in build['source_files'].items() if 'Transfac_PW' in k or 'Tranfac201803_Hs' in k}}}
    folder=delivery/'methods'/stage;folder.mkdir(parents=True,exist_ok=True)
    for name in ('image.docker.tar','image.sif'):
        path=folder/name
        if not path.exists():os.link(delivery/name,path)
    validation={'interface_and_execution':'passed','docker':'passed','apptainer':'passed','singularity':'passed','scientific_fidelity':'passed','scientific_fidelity_scope':'Two predefined real PBMC subsets, independent original R functions, fixed tolerances; development evidence only','runtime_scope':'Docker Desktop Linux; native SIF via non-root Apptainer/SingularityCE Docker helpers; bare-metal HPC not_run','profile_lifecycle':'draft','automatic_packaging':'not_run'}
    evidence=folder/'evidence';evidence.mkdir(exist_ok=True)
    write_json(evidence/'runtime.json',{'records':[r for r in runtime_records if r['stage']==stage]})
    write_json(evidence/'reference.json',comparison)
    write_json(evidence/'build.json',build)
    bundle={'protocol_version':'1.0.0','contract_id':tool['contract_id'],'tool':tool,'image_id':build['image_id'],'assets':[],'artifacts':artifacts,'validation':validation,'generation':generation}
    path=folder/'bundle.json';write_json(path,bundle);prepare_delivery(path);bundles.append(path)
# Keep runtime-source metadata portable; the host resolves delivered paths through
# its user registry. Rebuilding uses irena-capabilities.json in build_runtime.py.
registry['tools']=[t for t in registry['tools'] if not t['tool_id'].startswith('irena-')]
write_json(root/'tools/registry.json',registry)
for path in bundles:register_bundle(path)
example=delivery/'example';shutil.copytree(root/'examples/irena',example,dirs_exist_ok=True,ignore=shutil.ignore_patterns('case2','invalid-*'))
manifest=yaml.safe_load((root/'examples/irena/workflow.yaml').read_text())
for node in manifest['nodes']:
    node.pop('tool');node['bundle']=f'methods/{node["id"]}/bundle.json';node['request']='example/'+node['request']
write_json(delivery/'workflow.json',manifest)
shutil.copyfile(root/'biopack/standalone_workflow.py',delivery/'run_workflow.py')
workflow_registry=Path.home()/'.biopack/workflows.json'
existing=read_json(workflow_registry) if workflow_registry.exists() else {'workflows':[]}
item={'id':'irena-scrna-chr20-development','name':'IReNA · scRNA-only 五步流程',
      'scope':'真实 PBMC 小数据和 hg38 chr20 参考子集；五步原方法流程已验证。开发者完成适配，接口仍为 draft；不是全基因组、论文原数据或全自动封装验收。',
      'manifest':str(delivery/'workflow.json'),'manifest_sha256':sha256(delivery/'workflow.json'),
      'nodes':[n['id'] for n in manifest['nodes']],
      'validation':{'docker':'passed','apptainer':'passed','singularity':'passed','scientific_fidelity':'passed','bare_metal_hpc':'not_run'}}
existing['workflows']=[w for w in existing['workflows'] if w['id']!=item['id']]+[item];write_json(workflow_registry,existing)
report={'scope':item['scope'],'status':'passed','source_commit':build['source_commit'],'image_id':build['image_id'],'artifacts':artifacts,'runtime_comparison':runtime_records,'reference_comparison':comparison,'manual_interventions':generation['manual_interventions'],'automatic_unseen_method':'not_run','full_genome':'not_run','original_paper_dataset':'blocked_requires_accessible_data','bare_metal_hpc':'not_run','peak_memory_bytes':None,'model_cost':None,'build_evidence':'artifacts/irena-runtime-02/build.json','portable_launcher':'not_run','web_workflow':'not_run'}
write_json(root/'artifacts/irena-workflow-acceptance.json',report)
print({'registered_capabilities':len(bundles),'native_comparisons':len(runtime_records),'workflow':item['id']})

"""Assemble existing accepted images and evidence; no new scientific success claimed."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,os,sys,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc14'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import read_json,write_json,sha256,require,contract
from biopack.packaging.delivery import prepare_delivery
from biopack.packaging.environments import probe
from biopack.registry import register_bundle


def copy_example(request,example):
    request=Path(request);req=read_json(request);example.mkdir(parents=True)
    for role,descriptor in req['inputs'].items():
        original=(request.parent/descriptor['path']).resolve()
        if descriptor.get('sha256'):require(sha256(original)==descriptor['sha256'],'E_CHECKSUM','Example changed')
        dest=example/(role+''.join(original.suffixes));shutil.copyfile(original,dest)
        require(sha256(original)==sha256(dest),'E_CHECKSUM','Copied example differs')
        descriptor['path']=dest.name
        if descriptor.get('index'):
            original=(request.parent/descriptor['index']).resolve();dest=example/(role+'.index');shutil.copyfile(original,dest);descriptor['index']=dest.name
    write_json(example/'request.json',req)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--method',choices=['multivi','wnn','deeptools'],required=True);parser.add_argument('--delivery',default='01');parser.add_argument('--attempt',required=True);parser.add_argument('--selection',required=True);args=parser.parse_args()
    base=Path('D:/BioPack/gpb-capability-study-20261130');art=ROOT/'artifacts/gpb-capability-execution-20261130';method=args.method
    report_path=art/'multivi-sif-01/report.json' if method=='multivi' else base/f'{method}-attempt-{args.attempt}/report.json'
    observed=read_json(report_path)
    require(observed['status']==('passed_development_portability' if method=='multivi' else 'passed_complete_workflow'),'E_ACCEPTANCE','Complete analyses and original comparisons required')
    out=art/f'{method}-delivery-{args.delivery}';out.mkdir(exist_ok=False)
    target=base/f'portable-{method}-{args.delivery}';target.mkdir(exist_ok=False);evidence=target/'evidence';evidence.mkdir();(target/'assets').mkdir()
    record=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),parent_report=str(report_path),parent_report_sha256=sha256(report_path),new_model_calls=0,new_scientific_runs=0,new_builds=0,standalone_launcher='not_run',bundle=str(target/'bundle.json'))
    write_json(out/'report.json',record)
    try:
        shutil.copyfile(report_path,evidence/'analysis-report.json')
        if method=='multivi':
            plan=read_json(report_path.parent/'protocol.json');source=base/'multivi-images-01';tool=plan['method']['tool_record'];cid=tool['contract_id']
            require(len(observed['runs'])==2 and all(r['status']=='passed' and r['comparison']['status']=='passed' for r in observed['runs']),'E_ACCEPTANCE','Two input comparisons required')
            for name in ['protocol.json']:shutil.copyfile(report_path.parent/name,evidence/name)
            audit=ROOT/'artifacts/native-followup-20261128/multivi-unobserved-audit-01.json';shutil.copyfile(audit,evidence/'historical-comparison-audit.json')
            write_json(target/'interface.json',contract(cid));write_json(target/'software-inventory.json',probe(plan['method']['image_id']))
            bundle=dict(bundle_version='1.0.0',contract_id=cid,contract_lifecycle='draft',tool=tool,image_id=plan['method']['image_id'],assets=[],artifacts=observed['artifacts'],
                generation=dict(source='Retained developer-authored upstream adapter; no regenerated scientific code',human_modifications='Recorded development preparation; no automatic unseen claim'),
                validation=dict(interface_and_execution='passed',docker='passed',singularity='passed',apptainer='not_run',scientific_fidelity='passed',comparison_reference_scope='separately_declared_original_repeats',historical_second_input_comparison='failed',request_count=2,standalone_launcher='not_run'))
            requests=[x['request'] for x in plan['datasets']]
        else:
            original=Path(observed['bundle']);require(sha256(original)==observed['bundle_sha256'],'E_FROZEN','Accepted bundle changed');source=original.parent;bundle=read_json(original)
            require({r.get('dataset') for r in observed['runs'] if r.get('stage')=='docker_fidelity' and r.get('status')=='passed'}=={0,1},'E_ACCEPTANCE','Two Docker fidelity comparisons required')
            require({r.get('dataset') for r in observed['runs'] if r.get('stage')=='singularity_fidelity' and r.get('status')=='passed'}=={0,1},'E_ACCEPTANCE','Two SIF fidelity comparisons required')
            selection=art/(method+'-selection-'+args.selection);lock=read_json(selection/'lock.json');require(sha256(selection/'lock.json')==observed['selection_lock_sha256'],'E_FROZEN','Selection does not match the accepted run');requests=lock['requests']
            for name in ['interface.json','software-inventory.json','execution-plan.json','input-preflight.json']:
                if (source/name).is_file():shutil.copyfile(source/name,target/name)
            for name in ['docker-0.comparison.json','docker-1.comparison.json','singularity-0.comparison.json','singularity-1.comparison.json']:
                shutil.copyfile(report_path.parent/name,evidence/name)
            for name in ['classification.json','state.json']:shutil.copyfile(report_path.parent/'package'/name,evidence/name)
            shutil.copyfile(original,evidence/'original-bundle.json');shutil.copyfile(selection/'lock.json',evidence/'selection-lock.json')
            if (source/'assets').exists():shutil.copytree(source/'assets',target/'assets',dirs_exist_ok=True)
            bundle['validation'].update(scientific_fidelity='passed',docker='passed',singularity='passed',apptainer='not_run',standalone_launcher='not_run')
        for kind in ('docker_archive','sif'):
            item=bundle['artifacts'][kind];require(item['status']=='passed','E_IMAGE','Both image formats required')
            original=source/item['path'];require(sha256(original)==item['sha256'],'E_CHECKSUM','Image changed');shutil.copyfile(original,target/Path(item['path']).name);item['path']=Path(item['path']).name
        for i,request in enumerate(requests):
            copy_example(request,target/f'examples/{i}');shutil.copyfile(request,evidence/f'original-request-{i}.json')
        bundle['runtime_scope']='Docker on project WSL and native SingularityCE in offline nonroot Docker helper; direct HPC and Apptainer not_run'
        bundle['evidence']={'path':'evidence/analysis-report.json','sha256':sha256(evidence/'analysis-report.json')}
        bundle['acceptance_scope']='Complete selected workflow on two real inputs; retained development evidence, not automatic heldout success or all functions of the package'
        write_json(target/'bundle.json',bundle);prepare_delivery(target/'bundle.json')
        limitations=('MultiVI第二输入与历史原结果的比较仍为failed。这里使用另行冻结、未加观察器的原方法复跑结果，两份SIF均通过原容差；它不推翻历史失败。CPU每次训练完整500epochs，单次约80分钟，具体时间见evidence。' if method=='multivi' else '独立原方法的两份完整输入比较及Docker/SIF记录已通过。所有开发失败、修复和环境准备记录保留；不是未见方法从零自动封装成功。')
        (target/'WORKFLOW.md').write_text('# '+method+' 完整用法\n\n'+limitations+'\n\n复制整个目录到Linux，安装Python3.11+与Docker或SingularityCE。分析不需要网络、模型或密钥；一个镜像保留整条常用路线。\n\n```bash\npython3 run.py --request examples/0/request.json --output results/docker --runtime docker\npython3 run.py --request examples/1/request.json --output results/sif --runtime singularity\n```\n\n两份完整真实数据随包附带，输入路径相对于请求。自行提供数据时按interface.json填写尺度、身份、参考版本及校验值；输入和已有资产只读。输出包含result.json、provenance.json、logs/和核心分析文件。实际软件版本在software-inventory.json。\n\n本次只是已通过镜像的整理和校验，没有重新训练；新复制的独立run.py尚未在此方法上实跑，因此standalone_launcher明确记not_run。已有BioPack控制端可用相同bundle执行。目标HPC及Apptainer尚未验证，不以SIF文件存在代替运行证据。\n',encoding='utf8')
        previous=Path.home()/'.biopack/bundles.json'
        if previous.exists():shutil.copyfile(previous,out/'registry-before.json')
        record['registration']=register_bundle(target/'bundle.json')
        write_json(target/'checksums.json',{p.relative_to(target).as_posix():sha256(p) for p in target.rglob('*') if p.is_file() and p.name!='checksums.json'})
        record.update(status='passed_artifact_assembly',bundle_sha256=sha256(target/'bundle.json'),checksums_sha256=sha256(target/'checksums.json'))
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(out/'report.json',record);print(record['status'],record.get('error',''),flush=True)


if __name__=='__main__':main()

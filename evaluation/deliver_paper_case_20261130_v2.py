"""Publish a new portable copy only after frozen Docker/SIF and fidelity checks.

One additional independent Linux launcher run; no new native reference fit.
Original attempt bundles and all prior failures remain immutable.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,importlib,os,sys,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.interfaces.registry import interface_scope
from biopack.validation import validate_inputs,validate_output
from biopack.packaging.delivery import prepare_delivery
from biopack.registry import register_bundle


def registry_path():
    return Path(os.environ.get('BIOPACK_BUNDLE_REGISTRY',Path.home()/'.biopack/bundles.json'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',choices=['recent','historical'],required=True)
    parser.add_argument('--attempt',required=True);parser.add_argument('--selection',required=True);parser.add_argument('--delivery',required=True)
    a=parser.parse_args();base=Path('D:/BioPack/gpb-capability-study-20261130');art=ROOT/'artifacts/gpb-capability-execution-20261130'
    attempt=base/f'{a.case}-paper-attempt-{a.attempt}';selection=art/f'{a.case}-paper-selection-{a.selection}'
    outcome=read_json(attempt/'report.json');require(outcome['status']=='passed_selected_paper_route','E_ACCEPTANCE','Paper route has not passed Docker/SIF and comparison')
    lock=read_json(selection/'lock.json');require(outcome.get('complete_real_inputs')==2,'E_ACCEPTANCE','Both complete real inputs must pass');require(sha256(selection/'lock.json')==outcome['selection_sha256'],'E_FROZEN','Selection differs')
    original=Path(outcome['bundle']);require(sha256(original)==outcome['bundle_sha256'],'E_FROZEN','Original bundle changed')
    source=original.parent;folder=base/f'portable-{a.case}-paper-{a.delivery}';folder.mkdir(exist_ok=False)
    evidence=folder/'evidence';evidence.mkdir()
    out=art/f'{a.case}-paper-delivery-{a.delivery}';out.mkdir(exist_ok=False)
    b=read_json(original);write_json(evidence/'original-bundle.json',b)
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),parent_report=str(attempt/'report.json'),
                parent_report_sha256=sha256(attempt/'report.json'),bundle=str(folder/'bundle.json'),
                new_model_calls=0,new_native_fits=0,new_images=0,standalone='not_run',monetary_cost=None,
                concurrency='Other queued development jobs may be active; not isolated performance timing')
    save=lambda:write_json(out/'report.json',report);save()
    try:
        for name in ('image.docker.tar','image.sif','interface.json','execution-plan.json','software-inventory.json','input-preflight.json'):
            if (source/name).is_file():shutil.copyfile(source/name,folder/name)
        if (source/'assets').is_dir():shutil.copytree(source/'assets',folder/'assets')
        else:(folder/'assets').mkdir()
        for name in ('report.json','docker-0.comparison.json','docker-1.comparison.json','singularity-0.comparison.json','singularity-1.comparison.json'):
            shutil.copyfile(attempt/name,evidence/name)
        for name in ('state.json','classification.json'):
            shutil.copyfile(attempt/'package'/name,evidence/name)
        shutil.copyfile(attempt/'package/model/usage.json',evidence/'model-usage.json')
        examples=[]
        for i,request_path in enumerate(lock['requests']):
            request=Path(request_path);shutil.copyfile(request,evidence/f'original-request-{i}.json')
            example=folder/('examples/full-input' if i==0 else 'examples/additional-cohort');example.mkdir(parents=True)
            req=read_json(request)
            for role,descriptor in req['inputs'].items():
                input_path=(request.parent/descriptor['path']).resolve()
                require(sha256(input_path)==descriptor['sha256'],'E_CHECKSUM','Original input changed')
                target=example/(role+input_path.suffix);shutil.copyfile(input_path,target);descriptor['path']=target.name
                if descriptor.get('index'):
                    index=(request.parent/descriptor['index']).resolve();target=example/(role+'.index');shutil.copyfile(index,target);descriptor['index']=target.name
            write_json(example/'request.json',req);examples.append((example,req))
        # The independent launcher checks the complete additional cohort; both
        # original full inputs have already passed Docker/SIF and native fidelity.
        example,req=examples[1]
        b['validation'].update(original_method_comparison='passed',singularity='passed',apptainer='not_run',standalone_launcher='not_run')
        b['acceptance_scope']='Two complete real-data cohorts from one study; selected complete workflow, developer-qualified environment and explicit reconstruction; no whole-paper or unseen automatic claim'
        b['runtime_scope']='Docker on project WSL; native SIF with nonroot offline SingularityCE helper. Direct HPC not_run.'
        b['paper_case_evidence']={'path':'evidence/report.json','sha256':sha256(evidence/'report.json')}
        write_json(folder/'bundle.json',b);prepare_delivery(folder/'bundle.json')
        temporary=ROOT/f'.runtime/{a.case}-paper-portable-{a.delivery}';temporary.mkdir(exist_ok=False)
        output=out/'result';distro=process.wsl_distribution()
        require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Unexpected project runtime')
        command=['wsl.exe','--distribution',distro,'--user','biopack','--exec','env','TMPDIR='+process.linux_path(str(temporary)),
                 'python3',process.linux_path(str(folder/'run.py')),'--bundle',process.linux_path(str(folder/'bundle.json')),
                 '--request',process.linux_path(str(example/'request.json')),'--output',process.linux_path(str(output)),'--runtime','docker']
        tick=time.monotonic()
        with process.runtime_session(),(out/'launcher.log').open('wb') as log:
            child=process.Popen(command,stdout=log,stderr=process.STDOUT)
            try:code=child.wait(timeout=req['execution']['timeout_seconds']+240)
            except (process.TimeoutExpired,KeyboardInterrupt):
                child.kill();child.wait()
                from evaluation.formal_portable_launcher_checks import stop_owned
                report['cleanup']=stop_owned(temporary);raise
        report['launcher_seconds']=time.monotonic()-tick;report['returncode']=code;save()
        result=read_json(output/'result.json');require(code==0 and result['status']=='passed','E_ANALYSIS','Standalone run failed')
        with interface_scope(read_json(selection/'interfaces.json')):
            _,loaded=validate_inputs(req,example);validate_output(req,loaded,result['outputs']['core'],output)
        comparator=importlib.import_module('evaluation.gpb_'+a.case+'_paper_compare').compare
        comparison=comparator(output,Path(lock['independent_references'][1]),example/'request.json')
        write_json(out/'comparison.json',comparison);shutil.copyfile(out/'comparison.json',evidence/'standalone-comparison.json')
        report.update(standalone_dataset='additional_complete_cohort',complete_real_inputs=2,standalone='passed',comparison=comparison,result_sha256=sha256(output/'result.json'))
        b['validation']['standalone_launcher']='passed';b['standalone_receipt']={'path':'evidence/standalone-comparison.json','sha256':sha256(evidence/'standalone-comparison.json')}
        write_json(folder/'bundle.json',b);prepare_delivery(folder/'bundle.json')
        description=('论文指定的 edgeR 4.0.2 bulk RNA 路线。完整31个类器官和19417基因用于声明的过滤范围，16个治疗类器官用于固定细胞系比较；TMM、设计和过滤语句解释是预先声明的重建选择。'
                     if a.case=='recent' else '2020年论文的 Baron 重处理路线。完整8569细胞/20125基因经原QC、归一化、HVG、PCA、R Harmony、邻域、UMAP和五个分辨率Leiden，并按提供的GEO标签汇总ACE2/TMPRSS2。输入不等同于作者未公开的77842特征对象，标签不是恢复的作者人工注释。')
        (folder/'WORKFLOW.md').write_text('# 论文选定路线离线使用\n\n'+description+'\n\n复制整个目录到 Linux；需要 Python 3.11+ 标准库和 Docker 或 SingularityCE。运行不需要大模型、密钥或联网。一个镜像包含这条完整用法。\n\n```bash\npython3 run.py --request examples/full-input/request.json --runtime docker --output results/docker\npython3 run.py --request examples/full-input/request.json --runtime singularity --output results/sif\n```\n\nexamples/additional-cohort/request.json 提供第二份完整生物学队列；两个输入来自同一研究，不算两项独立研究。两份数据均已完成 Docker/SIF 和原方法比较，独立启动器另检查第二份数据。\n\n使用自己的数据时，按 interface.json 填写请求并提供正确层、单位、身份和SHA256；相对路径相对于请求文件。输出目录必须为空。公共结果为 result.json、provenance.json、logs/ 和接口规定的核心表；方法附加产物保留在输出目录。\n\nDocker、SIF helper、独立原方法比较及本机独立Linux启动器的证据分开保存在 evidence/。目标HPC和Apptainer尚未实测。这里仅复现选定计算路线；论文其余路线及完整生物学结论不在声明范围。软件版本在 software-inventory.json。此前失败和环境准备成本单独保留；此包不能计作未见方法从零自动成功。\n',encoding='utf8')
        if registry_path().is_file():shutil.copyfile(registry_path(),out/'registry-before.json')
        report['registration']=register_bundle(folder/'bundle.json')
        # register_bundle preserves old bundle versions and indexes real inventory.
        require(sha256(original)==outcome['bundle_sha256'],'E_PRESERVATION','Original attempt bundle changed')
        write_json(folder/'checksums.json',{p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='checksums.json'})
        report.update(status='passed',bundle_sha256=sha256(folder/'bundle.json'),checksums_sha256=sha256(folder/'checksums.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':main()

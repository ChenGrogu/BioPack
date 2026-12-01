"""Deliver the retained two-input Tangram workflow and test its independent launcher."""
from pathlib import Path
from datetime import datetime,timezone
import os,sys,shutil,time,importlib.util
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require,contract
from biopack.study import verify_files
from biopack.packaging.delivery import prepare_delivery
from biopack.packaging.environments import probe
from biopack.registry import register_bundle
from evaluation.deliver_remaining_capabilities_20261130 import copy_example


def main():
    study=Path('D:/BioPack/formal-study-20261125');art=ROOT/'artifacts/gpb-capability-execution-20261130'
    selection=study/'spatial-extra-sif-selection-01';lock=read_json(selection/'lock.json');method=lock['methods'][0]
    verify_files(method['files']);protocol=read_json(selection/'protocol.json');verify_files(protocol['native_reference_files']);verify_files(protocol['reference_files'])
    for p,h in lock['files'].items():
        if 'reference_populations' in p:require(sha256(CORE/Path(p).relative_to(ROOT))==h,'E_FROZEN','Interface changed')
    reports=[study/'spatial-analysis-02/report.json',study/'spatial-comparison-02/report.json',study/'spatial-extra-sif-analysis-01/report.json',study/'spatial-extra-sif-analysis-01/fidelity.json']
    require(all(read_json(p)['status']=='passed' for p in reports),'E_ACCEPTANCE','Four preceding evidence reports must pass')
    out=art/'tangram-delivery-01';out.mkdir(exist_ok=False);folder=Path('D:/BioPack/gpb-capability-study-20261130/portable-tangram-01');folder.mkdir(exist_ok=False);evidence=folder/'evidence';evidence.mkdir();(folder/'assets').mkdir()
    record=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),new_model_calls=0,new_builds=0,new_native_fits=0,standalone='not_run',bundle=str(folder/'bundle.json'),concurrency='May overlap MultiVI4CPU; not isolated timing')
    save=lambda:write_json(out/'report.json',record);save()
    try:
        for p in reports:shutil.copyfile(p,evidence/(p.parent.name+'-'+p.name))
        for name in ['lock.json','protocol.json']:shutil.copyfile(selection/name,evidence/name)
        artifacts=read_json(method['conversion_receipt'])
        for kind in ('docker_archive','sif'):
            p=Path(method['oci_archive'] if kind=='docker_archive' else method['sif']);shutil.copyfile(p,folder/p.name);require(sha256(folder/p.name)==artifacts[kind]['sha256'],'E_CHECKSUM','Image copy differs');artifacts[kind]['path']=p.name
        write_json(folder/'interface.json',contract(method['contract_id']));write_json(folder/'software-inventory.json',probe(method['image_id']))
        for i,ds in enumerate(lock['datasets']):
            require(sha256(ds['request'])==ds['request_sha256'],'E_FROZEN','Request changed');copy_example(ds['request'],folder/f'examples/{i}')
        bundle=dict(bundle_version='1.0.0',contract_id=method['contract_id'],contract_lifecycle='draft',tool=method['tool_record'],image_id=method['image_id'],assets=[],artifacts=artifacts,
            generation=dict(source='Retained developer-authored Tangram workflow; original compatibility repair recorded in evidence/protocol.json',human_modifications='Development adaptation; not unseen automatic onboarding'),
            validation=dict(interface_and_execution='passed',scientific_fidelity='passed',docker='passed',singularity='passed',apptainer='not_run',request_count=2,standalone_launcher='not_run'),
            runtime_scope='Native SingularityCE in nonroot offline Linux Docker helper; direct HPC not_run',evidence=dict(path='evidence/spatial-comparison-02-report.json',sha256=sha256(reports[1])),compatibility_repair=protocol['compatibility_repair'])
        write_json(folder/'bundle.json',bundle);prepare_delivery(folder/'bundle.json')
        temp=Path('D:/BioPack/gpb-capability-study-20261130/tangram-launcher-work-01');temp.mkdir(exist_ok=False)
        request=folder/'examples/0/request.json';result_dir=out/'result';distro=process.wsl_distribution();require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Unexpected runtime')
        cmd=['wsl.exe','--distribution',distro,'--user','biopack','--exec','env','TMPDIR='+process.linux_path(str(temp)),'python3',process.linux_path(str(folder/'run.py')),'--bundle',process.linux_path(str(folder/'bundle.json')),'--request',process.linux_path(str(request)),'--output',process.linux_path(str(result_dir)),'--runtime','docker']
        start=time.monotonic()
        with process.runtime_session(),(out/'launcher.log').open('wb') as log:
            child=process.Popen(cmd,stdout=log,stderr=process.STDOUT)
            try:code=child.wait(timeout=3840)
            except (process.TimeoutExpired,KeyboardInterrupt):
                child.kill();child.wait();from evaluation.formal_portable_launcher_checks import stop_owned
                record['cleanup']=stop_owned(temp);raise
        record.update(launcher_seconds=time.monotonic()-start,returncode=code);save()
        require(code==0 and read_json(result_dir/'result.json')['status']=='passed','E_EXECUTION','Independent launcher failed')
        file=study/'spatial-selection-02/reference/tangram_full_compare.py';spec=importlib.util.spec_from_file_location('frozen_tangram_comparator',file);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        comparison=module.compare(result_dir,study/'spatial-references-01/visium_mop/tangram-reference-populations');require(comparison['status']=='passed','E_FIDELITY','Original comparison failed');write_json(out/'comparison.json',comparison);shutil.copyfile(out/'comparison.json',evidence/'standalone-comparison.json')
        bundle['validation']['standalone_launcher']='passed';bundle['standalone_evidence']={'path':'evidence/standalone-comparison.json','sha256':sha256(evidence/'standalone-comparison.json')};write_json(folder/'bundle.json',bundle);prepare_delivery(folder/'bundle.json')
        (folder/'WORKFLOW.md').write_text('# Tangram 1.0.4 单细胞到空间映射\n\n一个镜像完成参考群体聚合、基因对齐和Tangram clusters模式空间映射，不按函数拆分。两份完整作者示例覆盖Visium与Slide-seq；群体到位置概率不等于细胞绝对组成，也不声称已验证全部Tangram功能。原ndarray API及C连续布局兼容修复有单独记录，原容差与独立原结果不改。\n\n复制整个目录到Linux，提供Python3.11+与Docker或SingularityCE；分析不需要网络或模型。\n\n```bash\npython3 run.py --request examples/0/request.json --runtime docker --output results/visium\npython3 run.py --request examples/1/request.json --runtime singularity --output results/slideseq\n```\n\n自行提供数据时按interface.json保留RNA原始计数层、参考标签、空间坐标/身份和外部训练基因集。参考与空间基因命名空间必须一致；训练基因不能来自评价目标。真实软件版本在software-inventory.json。两输入Docker/SIF和独立比较已有证据，新的独立Linux启动器对完整Visium输入另已实跑。直接HPC与Apptainer尚未测试。此项为开发后的能力交付，不算新增全自动方法成功。\n',encoding='utf8')
        registry=Path.home()/'.biopack/bundles.json'
        if registry.exists():shutil.copyfile(registry,out/'registry-before.json')
        record['registration']=register_bundle(folder/'bundle.json')
        write_json(folder/'checksums.json',{p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='checksums.json'})
        record.update(status='passed',standalone='passed',comparison=comparison,bundle_sha256=sha256(folder/'bundle.json'),checksums_sha256=sha256(folder/'checksums.json'))
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(record['status'],record.get('error',''),flush=True)


if __name__=='__main__':main()

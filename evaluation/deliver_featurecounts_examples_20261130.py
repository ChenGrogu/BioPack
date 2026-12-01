"""Repair example delivery for the existing featureCounts image, preserving history."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,os,sys,shutil,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc14'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.registry import register_bundle
from evaluation.capability_delivery_examples import compatible_examples,interface_definition
from evaluation.featurecounts_compare import compare

def link_or_copy(source,target):
    source=Path(source).resolve();target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    if source.drive.lower()==target.resolve().drive.lower():
        os.link(source,target);return 'same_volume_hardlink_not_independent_backup'
    shutil.copyfile(source,target);return 'copy'

def main():
    p=argparse.ArgumentParser();p.add_argument('--wait-report',action='append',default=[]);a=p.parse_args()
    out=ROOT/'artifacts/gpb-capability-execution-20261130/featurecounts-example-delivery-01';out.mkdir(exist_ok=False)
    target=Path('D:/BioPack/gpb-capability-study-20261130/portable-featurecounts-02')
    source=Path('D:/BioPack/formal-study-20261125/registered-library-081-01/environment-4/featurecounts-atac-paired.bundle.json')
    old=read_json(source);native_root=ROOT/'artifacts/formal-recovery-20261126/bulk-atac-complete-recovery-03'
    requests=[native_root/f'count-requests/{sample}.json' for sample in ['ENCFF415FEC','ENCFF646NWY']]
    reference=native_root/'counts/ENCFF415FEC/original'
    frozen=[Path(__file__),ROOT/'evaluation/capability_delivery_examples.py',ROOT/'evaluation/featurecounts_compare.py',source,source.parent/'run.py',*requests,*[p for p in reference.iterdir() if p.is_file()]]
    files={str(p):sha256(p) for p in frozen}
    write_json(out/'selection.json',dict(files=files,image_id=old['image_id'],requests=[str(p) for p in requests],reference=str(reference),
        original_method_changed=False,new_method_claim=False,reason='Old shared-environment index selected a differential-accessibility example for a region-counting method'))
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),bundle=str(target/'bundle.json'),new_images=0,new_model_calls=0,new_native_fits=0,runs=[],standalone_launcher='not_run',queue_wait_seconds=0)
    save=lambda:write_json(out/'report.json',report);save();tick=time.monotonic()
    try:
        while any(not Path(f).exists() or read_json(f).get('status') in ('running','queued') for f in a.wait_report):
            require(time.monotonic()-tick<28800,'E_QUEUE_TIMEOUT','Prior experiment still active');time.sleep(20)
        report['queue_wait_seconds']=time.monotonic()-tick;save()
        for path,expected in files.items():require(sha256(path)==expected,'E_FROZEN','Source/reference changed')
        target.mkdir(exist_ok=False);evidence=target/'evidence';shutil.copytree(source.parent/'evidence',evidence)
        shutil.copytree(source.parent/'specification',target/'specification')
        for name in ['run.py','software-inventory.json']:shutil.copyfile(source.parent/name,target/name)
        shutil.copyfile(interface_definition(source),target/'interface.json');shutil.copyfile(source,evidence/'original-bundle.json')
        storage=[]
        for kind in ['docker_archive','sif']:
            item=old['artifacts'][kind];original=source.parent/item['path'];require(sha256(original)==item['sha256'],'E_CHECKSUM','Image changed')
            destination=target/Path(item['path']).name;how=link_or_copy(original,destination);item['path']=destination.name;item['storage']=how
        accepted=read_json(native_root/'report.json');hashes={r.get('request_sha256') for r in accepted['runs'] if r.get('status')=='passed' and r.get('comparison',{}).get('status')=='passed'}
        for i,path in enumerate(requests):
            require(sha256(path) in hashes,'E_ACCEPTANCE','Example was not accepted on full input')
            req=read_json(path);require(req['contract_id']==old['contract_id'],'E_CONTRACT','Example interface mismatch')
            example=target/f'examples/{i}';example.mkdir(parents=True)
            for role,desc in req['inputs'].items():
                original=(path.parent/desc['path']).resolve();require(sha256(original)==desc['sha256'],'E_CHECKSUM','Input changed')
                destination=example/(role+''.join(original.suffixes));how=link_or_copy(original,destination)
                storage.append(dict(role=role,example=i,source=str(original),sha256=desc['sha256'],storage=how));desc['path']=destination.name
            write_json(example/'request.json',req);shutil.copyfile(path,evidence/f'original-request-{i}.json')
        old['example_delivery']={'source_bundle_sha256':sha256(source),'path_mapping_only':True,'original_images_and_adapter_unchanged':True}
        write_json(target/'bundle.json',old);require(len(compatible_examples(target/'bundle.json')[0])==2,'E_EXAMPLES','Two matching examples required')
        write_json(target/'example-storage.json',storage)
        temp=target.parent/'featurecounts-launcher-work-01';temp.mkdir(exist_ok=False);result=out/'result';distro=process.wsl_distribution();require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Unexpected WSL runtime')
        cmd=['wsl.exe','--distribution',distro,'--user','biopack','--exec','env','TMPDIR='+process.linux_path(str(temp)),'python3',process.linux_path(str(target/'run.py')),
             '--bundle',process.linux_path(str(target/'bundle.json')),'--request',process.linux_path(str(target/'examples/0/request.json')),
             '--output',process.linux_path(str(result)),'--runtime','docker']
        tick=time.monotonic()
        with process.runtime_session(),(out/'launcher.log').open('wb') as log:
            child=process.Popen(cmd,stdout=log,stderr=process.STDOUT)
            try:code=child.wait(timeout=7440)
            except (process.TimeoutExpired,KeyboardInterrupt):
                child.kill();child.wait();from evaluation.formal_portable_launcher_checks import stop_owned
                report['cleanup']=stop_owned(temp);raise
        report['runs'].append(dict(stage='standalone_launcher',status='passed' if code==0 else 'failed',returncode=code,elapsed_seconds=time.monotonic()-tick,output=str(result),dataset='ENCFF415FEC'));save()
        require(code==0 and read_json(result/'result.json')['status']=='passed','E_EXECUTION','Standalone analysis failed')
        comparison=compare(result,reference);write_json(out/'comparison.json',comparison);shutil.copyfile(out/'comparison.json',evidence/'standalone-comparison.json')
        old['validation']['standalone_launcher']='passed';old['standalone_evidence']={'path':'evidence/standalone-comparison.json','sha256':sha256(evidence/'standalone-comparison.json')}
        write_json(target/'bundle.json',old)
        (target/'WORKFLOW.md').write_text('# featureCounts 2.0.8 固定区域片段计数\n\n本包沿用已验证的共享OCI/SIF环境和原适配器，补齐两份完整GM12878 BAM的区域计数示例。没有新算法或新镜像。区域集合、计数单位和原过滤规则不变；不能用差异可及性的矩阵请求代替BAM计数请求。\n\n复制完整目录到Linux，提供Python3.11+及Docker或SingularityCE。\n\n```bash\npython3 run.py --request examples/0/request.json --runtime docker --output results/counts\npython3 run.py --request examples/1/request.json --runtime singularity --output results/counts-sif\n```\n\n第一份完整输入已另做独立Docker启动器分析，并与独立原方法逐区域整数计数及分配摘要精确比较。原两运行时科学证据保留于evidence；新独立SIF启动器和目标HPC未执行。大文件在本机使用同卷硬链接，不能视为独立备份。使用自有数据时按interface.json及原示例声明参考、区域身份、样本与配对片段单位。\n',encoding='utf8')
        for path,expected in files.items():require(sha256(path)==expected,'E_FROZEN','Original source/reference changed')
        registry=Path.home()/'.biopack/bundles.json'
        if registry.exists():shutil.copyfile(registry,out/'registry-before.json')
        report['registration']=register_bundle(target/'bundle.json')
        # Hardlinked input hashes were verified above. Do not include temporary
        # launcher workspace in the portable package's checksum manifest.
        write_json(target/'checksums.json',{p.relative_to(target).as_posix():sha256(p) for p in target.rglob('*') if p.is_file() and 'launcher-work' not in p.relative_to(target).parts and p.name!='checksums.json'})
        report.update(status='passed_artifact_assembly',standalone_launcher='passed',comparison=comparison,bundle_sha256=sha256(target/'bundle.json'),checksums_sha256=sha256(target/'checksums.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'],report.get('error',''),flush=True)

if __name__=='__main__':main()

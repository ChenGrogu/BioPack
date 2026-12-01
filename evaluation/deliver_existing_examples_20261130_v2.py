"""Add validated real-input examples to two existing portable bundles.

No scientific program or image is changed and no new analysis is claimed.
Original bundles remain intact; each new directory is separately registered.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,os,sys,shutil,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc14'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import read_json,write_json,sha256,require
from biopack.registry import register_bundle
from biopack.packaging.environments import probe
from evaluation.capability_delivery_examples import compatible_examples

def copy_or_link(source,target):
    source=Path(source).resolve();target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    if source.drive.lower()==target.resolve().drive.lower():os.link(source,target);return 'same_volume_hardlink_not_independent_backup'
    shutil.copyfile(source,target);return 'copy'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--wait-report',action='append',default=[]);args=parser.parse_args()
    out=ROOT/'artifacts/gpb-capability-execution-20261130/legacy-example-delivery-02';out.mkdir(exist_ok=False)
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),driver_sha256=sha256(__file__),new_images=0,new_scientific_runs=0,new_model_calls=0,methods=[],previous_failed_delivery=str(ROOT/'artifacts/gpb-capability-execution-20261130/legacy-example-delivery-01/report.json'),compatibility_fix='Preserve full embedded software_inventory; retain file receipt separately instead of replacing inventory with a path dictionary')
    save=lambda:write_json(out/'report.json',report);save();start=time.monotonic()
    try:
        while any(not Path(p).exists() or read_json(p).get('status') in ('running','queued') for p in args.wait_report):
            require(time.monotonic()-start<28800,'E_QUEUE_TIMEOUT','Earlier task still active');time.sleep(20)
        require(sha256(__file__)==report['driver_sha256'],'E_FROZEN','Driver changed while queued')
        base=Path('D:/BioPack/gpb-capability-study-20261130')
        sources=[('limma–voom',Path('D:/BioPack/failure-completion-20261127/portable-recovered-01/limma_voom/bundle.json'),'portable-limma-voom-03'),
                 ('MACS3',Path('D:/BioPack/formal-study-20261125/portable-generated-macs3-01/bundle.json'),'portable-macs3-03')]
        for name,original,foldername in sources:
            bundle=read_json(original);target=base/foldername;target.mkdir(exist_ok=False);input_receipts=[]
            # The cited prior analyses, rather than a filename convention,
            # determine which complete inputs may be copied as examples.
            if name=='limma–voom':
                previous=read_json(original.parent/'evidence/standalone.json');require(previous['status']=='passed' and previous['comparison']['status']=='passed','E_ACCEPTANCE','Prior full standalone did not pass')
                requests=[(Path(previous['request']),previous['request_sha256'])]
            else:
                previous=read_json(original.parent/'evidence/macs3__full.external-judge.json');require(previous['status']=='passed','E_ACCEPTANCE','Original analysis did not pass')
                requests=list(dict.fromkeys((Path(x['request']),x['request_sha256']) for x in previous['runs'] if x['status']=='passed' and x['runtime']=='docker'))
                require(len(requests)==2,'E_ACCEPTANCE','Two complete accepted inputs required')
            for path in original.parent.iterdir():
                if path.name in ('bundle.json','checksums.json','image.docker.tar','image.sif'):continue
                if path.is_dir():shutil.copytree(path,target/path.name)
                else:shutil.copyfile(path,target/path.name)
            shutil.copyfile(original,target/'evidence/original-bundle-before-examples.json')
            for kind in ('docker_archive','sif'):
                desc=bundle['artifacts'][kind];source=original.parent/desc['path'];require(sha256(source)==desc['sha256'],'E_CHECKSUM','Image changed')
                destination=target/Path(desc['path']).name;desc['storage']=copy_or_link(source,destination);desc['path']=destination.name
            for i,(request,expected) in enumerate(requests):
                require(sha256(request)==expected,'E_FROZEN','Accepted request changed');req=read_json(request)
                require(req['contract_id']==bundle['contract_id'],'E_CONTRACT','Incorrect example type')
                example=target/f'examples/{i}';example.mkdir(parents=True)
                for role,desc in req['inputs'].items():
                    source=(request.parent/desc['path']).resolve();require(sha256(source)==desc['sha256'],'E_CHECKSUM','Input changed')
                    destination=example/(role+''.join(source.suffixes));storage=copy_or_link(source,destination)
                    input_receipts.append(dict(example=i,role=role,source=str(source),sha256=desc['sha256'],storage=storage));desc['path']=destination.name
                    if desc.get('index'):
                        idx=(request.parent/desc['index']).resolve();dest=example/(role+'.index');copy_or_link(idx,dest);desc['index']=dest.name
                write_json(example/'request.json',req);shutil.copyfile(request,target/f'evidence/original-request-{i}.json')
            inventory=target/'software-inventory.json'
            if not inventory.exists():write_json(inventory,probe(bundle['image_id']))
            measured=read_json(inventory)
            require(measured.get('image_id')==bundle['image_id'],'E_CHECKSUM','Measured inventory image differs')
            bundle['software_inventory']=measured
            bundle['software_inventory_file']={'path':inventory.name,'sha256':sha256(inventory)}
            bundle['example_delivery']=dict(source_bundle=str(original),source_bundle_sha256=sha256(original),input_mapping='Only physical paths made relative; original data bytes and scientific parameters retained',new_analysis='not_run',new_model_calls=0,new_images=0)
            write_json(target/'bundle.json',bundle);write_json(target/'example-storage.json',input_receipts)
            require(len(compatible_examples(target/'bundle.json')[0])==len(requests),'E_EXAMPLES','Missing matching requests')
            (target/'WORKFLOW.md').write_text('# '+name+' 离线示例补充\n\n本包复用既有通过原方法比较的镜像与适配器，增加此前实际分析使用的完整公开输入。路径改为相对请求文件，数据内容和科学参数不变；本步骤没有新增分析或自动封装成功。旧bundle和全部失败保留。\n\n```bash\npython3 run.py --request examples/0/request.json --runtime docker --output results/example\npython3 run.py --request examples/0/request.json --runtime singularity --output results/example-sif\n```\n\n复制整个目录到Linux，提供Python3.11+及对应容器运行时；分析无需大模型或网络。输入输出定义在interface.json，实际环境清单在software-inventory.json。当前复制路径上的独立启动器未重跑；既有运行时与原方法比较状态见bundle及evidence，不能推定新的目标HPC验证。大文件本机使用同卷硬链接，不是独立备份。\n',encoding='utf8')
            from biopack.packaging.environments import index_bundle
            index_bundle(target/'bundle.json')  # Verify inventory before changing the default method list.
            registration=register_bundle(target/'bundle.json')
            write_json(target/'checksums.json',{p.relative_to(target).as_posix():sha256(p) for p in target.rglob('*') if p.is_file() and p.name!='checksums.json'})
            report['methods'].append(dict(method=name,status='passed_artifact_assembly',bundle=str(target/'bundle.json'),bundle_sha256=sha256(target/'bundle.json'),examples=len(requests),registration=registration,new_scientific_runs=0));save()
        report['status']='passed_artifact_assembly'
    except Exception as exc:report.update(status='failed',error=str(exc),code=getattr(exc,'code','E_DELIVERY'))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'],report.get('error',''),flush=True)

if __name__=='__main__':main()

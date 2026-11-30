"""Create portable bundles for six already-tested methods, sharing three images.

No generated code, image build or scientific test occurs in this operation.
The prior method evidence and the new launcher validation remain separate.
"""
import json
import os
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require,contract
from biopack.arena import archive_source_ids

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'


def main():
    out=STUDY/'portable-initial-methods-01';out.mkdir(exist_ok=False)
    record=dict(status='preparing',groups=[],new_images_built=0,new_scientific_analyses=0,
        new_model_calls=0,new_standalone_launcher_validation='not_run',human_measurements='not_run',
        driver_sha256=sha256(__file__),hardlinks_are_not_independent_backups=True)
    write_json(out/'delivery-index.json',record)
    try:
        lock_path=STUDY/'arena-added-selection-01/lock.json';lock=read_json(lock_path)
        audit_path=SSD/'interchangeability-audit-01/report.json';audit=read_json(audit_path)
        require(audit['status']=='passed_integrity_audit','E_EVIDENCE','Prior same-request evidence required')
        groups={}
        for method in lock['methods']:groups.setdefault(method['image_id'],[]).append(method)
        require(len(groups)==3 and all(len(ms)==2 for ms in groups.values()),'E_PROTOCOL','Expected six original methods in three shared environments')
        for number,(image,methods) in enumerate(groups.items(),1):
            folder=out/f'environment-{number}';folder.mkdir();evidence=folder/'evidence';evidence.mkdir()
            representative=methods[0];cid=representative['contract_id']
            require(all(m['contract_id']==cid and m['image_id']==image for m in methods),'E_INCOMPATIBLE','Shared group differs')
            conversion=Path(representative['conversion_receipt']);receipt=read_json(conversion)
            require(sha256(conversion)==representative['files'][str(conversion)],'E_FROZEN','Original conversion receipt changed')
            group=dict(image_id=image,contract_id=cid,folder=folder.name,methods=[],artifacts={},
                       package_status='prepared',new_standalone_launcher_validation='not_run')
            for key,field,name in [('docker_archive','oci_archive','image.docker.tar'),('sif','sif','image.sif')]:
                source=Path(representative[field]);expected=receipt[key]['sha256']
                require(receipt[key]['status']=='passed' and sha256(source)==expected,'E_CHECKSUM','Existing image bytes differ')
                target=folder/name
                try:os.link(source,target);storage='same_volume_hardlink'
                except OSError:shutil.copyfile(source,target);storage='verified_copy'
                require(sha256(target)==expected,'E_CHECKSUM','Portable image differs')
                group['artifacts'][key]=dict(status='passed',path=name,sha256=expected,size_bytes=target.stat().st_size,storage=storage)
            _,ids=archive_source_ids(folder/'image.docker.tar');require(image in ids,'E_IMAGE','Archive identity mismatch')
            shutil.copyfile(conversion,evidence/'conversion.json')
            shutil.copyfile(ROOT/'biopack/standalone.py',folder/'run.py')
            write_json(folder/'interface.json',contract(cid))
            # Keep the original schema tree paths so every JSON reference stays
            # resolvable in this documentation subtree without a controller.
            for name in ('task_specs','data_types','taxonomy','extensions','interfaces'):
                for source in (ROOT/name).rglob('*'):
                    if source.is_file() and source.suffix in ('.json','.yaml','.yml'):
                        target=folder/'specification'/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
            guide=[]
            for method in methods:
                tool=method['tool_record'];require(not tool.get('assets'),'E_ASSET','This delivery operation supports these asset-free original tools only')
                fixed=Path(method['fixed_tool']);require(sha256(fixed)==method['files'][str(fixed)],'E_FROZEN','Original tool description changed')
                selected=[r for r in audit['runs'] if r['method']==method['id']]
                write_json(evidence/(method['id']+'.recorded-runs.json'),dict(audit_report_sha256=sha256(audit_path),runs=selected,
                    scope='Prior execution and byte-integrity evidence; original-method comparisons remain separate reports'))
                descriptor=dict(bundle_version='1.0.0',contract_id=cid,tool=tool,image_id=image,assets=[],
                    artifacts=group['artifacts'],source='Existing development method, not a new heldout generation',
                    automatic_generation=False,new_standalone_launcher_validation='not_run',
                    evidence=dict(path='evidence/'+method['id']+'.recorded-runs.json',sha256=sha256(evidence/(method['id']+'.recorded-runs.json'))),
                    interface_lifecycle='draft',runtime_scope='Prior Docker WSL and native SIF in nonroot offline Linux helper; direct target HPC not_run')
                filename=method['id']+'.bundle.json';write_json(folder/filename,descriptor)
                group['methods'].append(dict(tool_id=method['id'],family=method['family'],version=tool['version'],bundle=filename,sha256=sha256(folder/filename)))
                guide.append(f"python3 run.py --bundle {filename} --request /data/job.json --runtime docker --output /results/{method['id']}-docker\n"
                             f"python3 run.py --bundle {filename} --request /data/job.json --runtime singularity --output /results/{method['id']}-sif")
            (folder/'README.md').write_text(f'''# 已有真实数据方法包\n\n接口：`{cid}`。本目录两个方法共用一份 Docker 归档和一份原生 SIF，使用不同 bundle 选择方法。\n\n目标机需要 Python 3.11+ 标准库及 Docker 或 SingularityCE；运行不需要 BioPack 控制端、大模型或联网。复制整个目录，并另外提供符合接口的真实输入和请求。请求相对路径相对于请求文件。\n\n```bash\n{chr(10).join(guide)}\n```\n\n`interface.json` 是接口定义；其引用的 schema 树在 `specification/`。结果包含核心输出、result.json、provenance.json 和 logs。相同接口且满足输入前提时，方法间只更换 bundle 和外部输出目录。完整的既有数据执行证据在 evidence/；本轮只整理交付，不新增拟合，也尚未验证本目录的新独立启动器路径。目标 HPC 验证和完整目录生命周期仍未完成。\n\n镜像在本机使用已核验的同卷硬链接，不是独立备份。复制到另一台机器后只需保留本目录每种格式的一份文件。不要编辑镜像或把导出文件当训练数据。失败的旧执行保留在记录中，不与恢复轮合并为首次成功。\n''',encoding='utf8')
            group['files']={p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name not in ('image.docker.tar','image.sif')}
            record['groups'].append(group);write_json(out/'delivery-index.json',record)
        record.update(status='prepared_shared_artifacts_not_new_runtime_validation',source_lock_sha256=sha256(lock_path),
                      prior_byte_integrity_audit_sha256=sha256(audit_path))
    except Exception as exc:record.update(status='incomplete',code=getattr(exc,'code','E_DELIVERY'),error=str(exc))
    write_json(out/'delivery-index.json',record);print(json.dumps(dict(status=record['status'],output=str(out),groups=len(record['groups']))))


if __name__=='__main__':main()

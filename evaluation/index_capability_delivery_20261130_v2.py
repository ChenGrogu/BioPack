"""Build a method/image index from actual bundles, without counting shared images twice."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,csv,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.capability_delivery_examples import compatible_examples


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def example_relative_path(request,bundle_root):
    # The index is produced on Windows, but its examples are Linux commands.
    return request.relative_to(bundle_root).as_posix()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--summary',required=True);parser.add_argument('--output',required=True);a=parser.parse_args()
    summary_path=Path(a.summary);summary=read(summary_path);out=Path(a.output);out.mkdir(exist_ok=False)
    base=Path('D:/BioPack');art=ROOT/'artifacts/gpb-capability-execution-20261130'
    portable={'Scanpy':base/'gpb-capability-study-20261129/portable-scanpy-01/bundle.json','Squidpy':base/'gpb-capability-study-20261129/portable-squidpy-01/bundle.json'}
    tangram=art/'tangram-delivery-01/report.json'
    if tangram.exists() and read(tangram).get('status')=='passed':portable['Tangram']=Path(read(tangram)['bundle'])
    featurecounts=art/'featurecounts-example-delivery-01/report.json'
    if featurecounts.exists() and read(featurecounts).get('status')=='passed_artifact_assembly':portable['featureCounts']=Path(read(featurecounts)['bundle'])
    legacy=art/'legacy-example-delivery-02/report.json'
    if legacy.exists():
        for entry in read(legacy).get('methods',[]):
            if entry['status']=='passed_artifact_assembly':portable[entry['method']]=Path(entry['bundle'])
    for method,label in [('MultiVI','multivi'),('Seurat WNN','wnn'),('deepTools','deeptools')]:
        p=art/f'{label}-delivery-01/report.json'
        if p.exists() and read(p).get('status')=='passed_artifact_assembly':portable[method]=Path(read(p)['bundle'])
    images={};methods=[];checked={};text=['# 六类组学方法运行索引','', '这是固定14方法的已有能力与离线包索引。完成比例不等于从零全自动成功率；未通过项目保留在分母。本轮镜像面向Linux x86_64。复制完整包目录后运行，不能只复制bundle.json。所有例子相对请求文件解析数据路径。','']
    for row in summary['methods']:
        method=dict(method=row['method'],group=row['group'],workflow=row['workflow'],version=row.get('version'),analysis_status=row['ability'],contract_id=row.get('contract_id'),bundle=None,delivery_status='not_run',notes=row.get('notes',[]),evidence=row['evidence'])
        p=portable.get(row['method'],Path(row['bundle']) if row.get('bundle') else None)
        if p and p.is_file() and row['ability']=='passed':
            b=read(p);iid=b['image_id'];method.update(contract_id=b['contract_id'],bundle=str(p),bundle_sha256=digest(p),image_id=iid,tool_id=b['tool']['tool_id'])
            image=images.setdefault(iid,dict(image_id=iid,methods=[],locations=[],artifacts={}))
            image['methods'].append(row['method']);image['locations'].append(str(p.parent));valid=True
            for kind in ('docker_archive','sif'):
                item=b['artifacts'][kind];file=(p.parent/item.get('path','')).resolve()
                if item.get('status')!='passed' or not file.is_file():valid=False;continue
                if str(file) not in checked:checked[str(file)]=digest(file)
                if checked[str(file)]!=item['sha256']:raise ValueError('Delivered image checksum mismatch: '+str(file))
                if kind in image['artifacts'] and image['artifacts'][kind]['sha256']!=item['sha256']:
                    # Separately compressed SIF files may derive from one OCI image.
                    image['artifacts'][kind].setdefault('additional_encodings',[]).append(dict(path=str(file),sha256=item['sha256']))
                else:image['artifacts'][kind]=dict(path=str(file),sha256=item['sha256'],size_bytes=file.stat().st_size,status='checksum_passed')
            method['delivery_status']='verified_image_files' if valid else 'incomplete_image_files'
            method['standalone_launcher']=b.get('validation',{}).get('standalone_launcher','not_run')
            examples,rejected=compatible_examples(p)
            method['rejected_examples']=rejected
            method['examples']=[example_relative_path(e,p.parent) for e in examples]
            request=method['examples'][0] if examples else '/data/job.json'
            method['docker_command']=f'python3 run.py --bundle "{p.name}" --request "{request}" --runtime docker --output results/{b["tool"]["tool_id"]}-docker'
            method['singularity_command']=method['docker_command'].replace('--runtime docker','--runtime singularity').replace('-docker','-sif')
            text += ['## '+row['method'],'',f"目录：`{p.parent}`。版本：{method['version']}。接口：`{method['contract_id']}`。",'', '```bash',method['docker_command'],method['singularity_command'],'```','', 'Docker/SIF分析、独立原方法比较及独立启动器状态请分别查看bundle和证据；直接HPC检查不由helper结果推定。','']
            print(row['method'],method['delivery_status'],flush=True)
        else:text += ['## '+row['method'],'',f"状态：{row['ability']}；尚无本轮可交付结论。",'']
        methods.append(method)
    record=dict(status='indexed_actual_delivery',created_utc=datetime.now(timezone.utc).isoformat(),summary=str(summary_path),summary_sha256=digest(summary_path),selected_methods=14,analysis_complete=summary['complete'],verified_method_deliveries=sum(m['delivery_status']=='verified_image_files' for m in methods),unique_oci_images=len(images),methods=methods,images=list(images.values()),automatic_success_rate=None,scope='Selected workflows; original failures and development intervention remain in source evidence; no whole-paper/all-functions claim')
    (out/'index.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'RUN-METHODS.md').write_text('\n'.join(text),encoding='utf8')
    with (out/'methods.tsv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['group','method','version','workflow','contract_id','analysis_status','delivery_status','bundle','image_id','standalone_launcher'];w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(methods)
    (out/'checksums.json').write_text(json.dumps({p.name:digest(p) for p in out.iterdir() if p.is_file()},indent=2),encoding='utf8')
    print('Indexed',len(methods),'methods,',len(images),'unique OCI images',flush=True)


if __name__=='__main__':main()

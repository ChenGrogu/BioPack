"""Materialize existing complete-input diagnostics as a relocatable example bank.

No scientific method or changed catalogue rule is created. New output faults
are explicitly labelled diagnostic fixtures, separate from historical results.
"""
import argparse
import copy
from datetime import datetime,timezone
import os
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.deliver_training_recovery_20261127 import copy_evidence_tree

STUDY=Path('D:/BioPack/formal-study-20261125')
PROFILES={
 'cell_annotation/reference_transfer@2.0.0':'task_specs/cell_annotation/reference_transfer_v2',
 'differential_expression/bulk_design_counts@1.0.0':'task_specs/differential_expression/bulk_design_counts',
 'dimensionality_reduction/atac_binary_embedding@1.0.0':'task_specs/dimensionality_reduction/atac_binary_embedding'}


def common_output_rows(rows):
    """Select a complete method group by exact request hash, not row position."""
    groups={};methods={}
    for row in rows:
        if row['runtime']!='docker':continue
        cid=row['contract_id'];require(cid in PROFILES,'E_CONTRACT','Unexpected example interface')
        require(row['status']==row['independent_fidelity']=='passed','E_UPSTREAM','Accepted historical method output required')
        methods.setdefault(cid,set()).add(row['method'])
        bucket=groups.setdefault((cid,row['request_sha256']),{})
        require(row['method'] not in bucket,'E_EVIDENCE','Duplicate method/request output')
        bucket[row['method']]=row
    selected=[]
    for cid,expected in methods.items():
        complete=[bucket for (profile,_),bucket in groups.items() if profile==cid and set(bucket)==expected]
        require(complete,'E_EVIDENCE','No byte-identical request group covers every selected method')
        selected.extend(complete[0].values())
    return selected


def output_negative_examples(root,cases):
    """Single content faults in copies of full outputs, never scientific fits."""
    import pandas as pd
    import anndata as ad
    import numpy as np
    mutations={
        'cell_annotation/reference_transfer@2.0.0':['object_order','unknown_label','score_missingness'],
        'differential_expression/bulk_design_counts@1.0.0':['feature_order','pvalue_range','tested_missing_statistic'],
        'dimensionality_reduction/atac_binary_embedding@1.0.0':['object_order','nonfinite_embedding','wrong_source']}
    for cid,names in mutations.items():
        case=next(c for c in cases if c['kind']=='output' and c['contract_id']==cid)
        source_receipt=root/case['result'];original=read_json(source_receipt)
        descriptor=original['outputs']['core'];source=source_receipt.parent/descriptor['path']
        require(sha256(source)==descriptor['sha256'],'E_CHECKSUM','Unbound source output')
        for mutation in names:
            name=cid.split('/')[0]+'_'+mutation;folder=root/'invalid-outputs'/name;folder.mkdir(parents=True)
            target=folder/Path(descriptor['path']).name
            if descriptor['format']=='tsv':
                table=pd.read_csv(source,sep='\t',dtype=str,keep_default_na=False)
                if mutation in ('object_order','feature_order'):
                    order=list(range(len(table)));order[0],order[1]=order[1],order[0];table=table.iloc[order]
                elif mutation=='unknown_label':
                    index=table.index[table.assignment_status.eq('assigned')][0]
                    table.loc[index,'label']='__biopack_invalid_unknown_label__'
                elif mutation=='score_missingness':
                    index=table.index[0];table.loc[index,'score']='';table.loc[index,'score_kind']='probability'
                elif mutation=='pvalue_range':table.loc[table.index[0],'pvalue']='1.25'
                elif mutation=='tested_missing_statistic':
                    index=table.index[table.test_status.eq('tested')][0];table.loc[index,'statistic']=''
                table.to_csv(target,sep='\t',index=False)
            else:
                require(descriptor['format']=='h5ad','E_FORMAT','Unknown output fixture format')
                obj=ad.read_h5ad(source)
                if mutation=='object_order':
                    order=np.arange(obj.n_obs);order[0],order[1]=order[1],order[0];obj=obj[order,:].copy()
                elif mutation=='nonfinite_embedding':obj.X[0,0]=np.nan
                elif mutation=='wrong_source':obj.uns['biopack']['source_matrix_sha256']='0'*64
                obj.write_h5ad(target)
            fixture=dict(status='expected_invalid_fixture',contract_id=cid,outputs={'core':{
                **descriptor,'path':target.name,'sha256':sha256(target)}},
                fixture_provenance=dict(mutation=mutation,source_result=case['result'],source_result_sha256=case['result_sha256'],
                    source_output_sha256=descriptor['sha256'],scientific_analysis=False,
                    expected_error_code='E_OUTPUT',labels='Developer-defined; independent review pending'))
            write_json(folder/'fixture.json',fixture)
            cases.append(dict(id='invalid_output__'+name,kind='output_negative',contract_id=cid,
                request=case['request'],request_sha256=case['request_sha256'],expected='rejected',expected_error_code='E_OUTPUT',
                result=(folder/'fixture.json').relative_to(root).as_posix(),result_sha256=sha256(folder/'fixture.json'),
                mutation=mutation,original_positive_case=case['id']))


def relocate_request(source,target,root,assets):
    source,target,root=map(Path,(source,target,root));req=read_json(source);original=copy.deepcopy(req)
    for role,desc in req['inputs'].items():
        path=(source.parent/desc['path']).resolve();expected=desc['sha256']
        require(path.is_file() and sha256(path)==expected,'E_CHECKSUM','Original example input changed')
        asset=root/assets[expected]['path'] if expected in assets else root/'assets'/(expected+path.suffix)
        if expected not in assets:
            asset.parent.mkdir(exist_ok=True);shutil.copyfile(path,asset)
            require(sha256(asset)==expected,'E_CHECKSUM','Relocated input differs')
            assets[expected]=dict(path=asset.relative_to(root).as_posix(),bytes=asset.stat().st_size,sources=[str(path)])
        elif str(path) not in assets[expected]['sources']:assets[expected]['sources'].append(str(path))
        require(sha256(asset)==expected,'E_CHECKSUM','Shared asset mismatch')
        desc['path']=os.path.relpath(asset,target.parent).replace('\\','/')
    target.parent.mkdir(parents=True,exist_ok=True);write_json(target,req)
    stripped=lambda r:{**r,'inputs':{k:{kk:vv for kk,vv in v.items() if kk!='path'} for k,v in r['inputs'].items()}}
    require(stripped(req)==stripped(original),'E_SEMANTICS','Relocation may change only physical input paths')
    return dict(source_request=str(source),source_sha256=sha256(source),request=target.relative_to(root).as_posix(),
        request_sha256=sha256(target),contract_id=req['contract_id'],transformation='Input paths only; exact input bytes, parameters and execution retained')


def main(output):
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    assets={};cases=[];sources={};engine={}
    formal_path=STUDY/'semantic-analysis-01/report.json';formal=read_json(formal_path)
    require(formal['status']=='completed','E_UPSTREAM','Terminal original semantic check required')
    plan_path=STUDY/'semantic-inputs-01/plan.json';plan=read_json(plan_path)
    sources[str(formal_path)]=sha256(formal_path);sources[str(plan_path)]=sha256(plan_path)
    for case in plan['cases']:
        source=STUDY/'semantic-inputs-01'/case['id']
        if read_json(source/'valid.json')['contract_id'] not in PROFILES:continue
        for validity,kind,expected in [('valid','input_positive','accepted'),('invalid','input_negative','rejected')]:
            old=[r for r in formal['runs'] if r['case']==case['id'] and r['validity']==validity and r['arm']=='json_schema_and_file_semantics']
            require(len(old)==1 and old[0]['correct'],'E_EVIDENCE','Original diagnostic did not meet its frozen label')
            src=source/(validity+'.json');require(sha256(src)==old[0]['request_sha256'],'E_CHECKSUM','Original diagnostic request differs')
            record=relocate_request(src,root/'cases'/case['id']/(validity+'.json'),root,assets)
            cases.append(dict(**record,id=case['id']+'__'+validity,kind=kind,expected=expected,
                expected_error_code=case['expected_error_code'] if validity=='invalid' else None,
                original_diagnostic_report=str(formal_path),label_provenance='Previously fixed developer-defined violation; independent review pending'))
    arena_path=ROOT/'artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json'
    arena=read_json(arena_path);sources[str(arena_path)]=sha256(arena_path);output_rows=[]
    for row in common_output_rows(arena['rows']):
        require(sha256(row['request'])==row['request_sha256'],'E_CHECKSUM','Accepted request changed')
        output_rows.append(dict(method=row['method'],request=row['request'],result_dir=row['result_path'],
            result_sha256=row['result_sha256'],source_report=str(arena_path),independent_fidelity='passed_previous_record_not_rerun'))
    atac_path=STUDY/'atac-binary-analysis-01/report.json';atac=read_json(atac_path);sources[str(atac_path)]=sha256(atac_path)
    selection_path=STUDY/'atac-binary-selection-01/lock.json';selection=read_json(selection_path)
    sources[str(selection_path)]=sha256(selection_path)
    refs=[STUDY/'atac-reference-recovery-01/report.json',STUDY/'atac-binary-references-01/report.json']
    for ref in refs:sources[str(ref)]=sha256(ref)
    for row in atac['runs']:
        if row['dataset']!='10k_PBMC_Multiome_nextgem_Chromium_X':continue
        require(row['status']=='passed','E_UPSTREAM','Historical ATAC output failed')
        reference=[r for p in refs for r in read_json(p)['runs'] if r['dataset']==row['dataset'] and r['method']==row['method'] and r['status']=='passed']
        require(len(reference)==1 and reference[0]['comparison']['status']=='passed','E_EVIDENCE','Unique passed native comparison required')
        ds=next(d for d in selection['datasets'] if d['id']==row['dataset'])
        output_rows.append(dict(method=row['method'],request=ds['request'],result_dir=row['output'],result_sha256=row['result_sha256'],
            source_report=str(atac_path),independent_fidelity='passed_previous_record_not_rerun'))
    for row in output_rows:
        src=Path(row['result_dir']);require(sha256(src/'result.json')==row['result_sha256'],'E_CHECKSUM','Historical output changed')
        name=row['method'];dest=root/'outputs'/name;copy_evidence_tree(src,dest)
        record=relocate_request(row['request'],root/'cases'/('output_'+name)/'request.json',root,assets)
        cases.append(dict(**record,id='output__'+name,kind='output',expected='accepted',result=(dest/'result.json').relative_to(root).as_posix(),
            result_sha256=sha256(dest/'result.json'),original_evidence=row))
    output_negative_examples(root,cases)
    request_groups=[]
    for cid in PROFILES:
        group=[c for c in cases if c['kind']=='output' and c['contract_id']==cid]
        require(len(group)>=2 and len({c['source_sha256'] for c in group})==len({c['request_sha256'] for c in group})==1,
            'E_INTERCHANGEABILITY','Example methods need identical original and relocated requests')
        request_groups.append(dict(contract_id=cid,methods=[c['id'] for c in group],
            source_request_sha256=group[0]['source_sha256'],relocated_request_sha256=group[0]['request_sha256'],
            scope='Historical output group and path-only relocation; methods were not rerun here'))
    for profile,relative in PROFILES.items():
        directory=ROOT/relative
        for src in directory.iterdir():
            if src.is_file():
                dst=root/'specification-snapshots'/Path(relative).name/src.name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
                engine['resources/'+src.relative_to(ROOT).as_posix()]=sha256(src)
    for path in (ROOT/'data_types').rglob('*.json'):engine['resources/'+path.relative_to(ROOT).as_posix()]=sha256(path)
    for name in ('common.py','validation.py','annotation_v2.py','bulk_design.py','atac_binary.py','atac_representation.py','interfaces/registry.py'):
        path=ROOT/'biopack'/name
        engine['code/'+name]=sha256(path)
    for path in (ROOT/'task_specs').glob('*.json'):engine['resources/'+path.relative_to(ROOT).as_posix()]=sha256(path)
    shutil.copyfile(ROOT/'evaluation/verify_profile_example_bank.py',root/'verify.py')
    shutil.copyfile(Path(__file__),root/'build_source.py')
    evidence=root/'historical-evidence';evidence.mkdir()
    for source,digest in sources.items():shutil.copyfile(source,evidence/(digest+'.json'))
    (root/'README.md').write_text('''# 三个标准接口的完整真实输入例证包

本包关联既有公开完整数据、固定的输入错误示例及历史方法输出，并加入九项单独改变输出内容的反例。没有新科学拟合、模拟生物数据或模型调用。
原始文件只读复制并按 SHA256 复核；请求仅修改相对输入路径，没有修改输入语义、参数或资源。
负例是故意改变一个前提的数据诊断，不是用于生物学结论的观测。标签来自既有开发者定义，独立审阅仍待完成。
输出反例只更改历史结果的副本，使用 expected_invalid_fixture 状态；原方法没有生成这些错误结果。
反例更新文件校验值后再执行内容检查，避免仅因文件哈希改变而被拒绝。输入请求与对应历史正例逐字节一致。
历史方法比较已通过的记录予以保存，但本包仅重做输入/输出规范检查，不新增容器或原方法一致性次数。
冻结目录和验证器未修改，三个 profile 仍为 draft；本包是外部例证索引，尚未回写目录 examples 或提升生命周期。

在已安装相同 BioPack 0.8.1 校验组件及其依赖的环境中：

```bash
python verify.py --manifest manifest.json --output new-verification.json
```

可以移动整个目录再运行；原始来源绝对路径仅作追溯，验证使用包内相对路径。禁止只复制请求而遗漏 assets。
manifest.json 包含全部内容校验值、绑定的验证器版本、正反例错误码和方法输出来源。
日志、既有失败及原正式比较保持原记录；新验证文件必须使用不同文件名。
''',encoding='utf8')
    files={p.relative_to(root).as_posix():sha256(p) for p in root.rglob('*') if p.is_file()}
    manifest=dict(status='prepared_portable_examples',created_utc=datetime.now(timezone.utc).isoformat(),profiles=list(PROFILES),
        cases=cases,assets=assets,files=files,engine_files=engine,source_evidence=sources,request_groups=request_groups,
        biological_data_subsampled=False,scientific_methods_run=0,original_method_comparisons_added=0,
        input_example_pairs=sum(c['kind']=='input_positive' for c in cases),historical_output_examples=len(output_rows),
        output_negative_examples=sum(c['kind']=='output_negative' for c in cases),
        independent_review='pending',catalogue_files_modified=False,lifecycle_promotion=False)
    write_json(root/'manifest.json',manifest);print(root/'manifest.json',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);main(parser.parse_args().output)

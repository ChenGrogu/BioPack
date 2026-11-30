"""Prepare a declared development trial; no adapter or model response is supplied."""
import copy,json,shutil,subprocess
from pathlib import Path
import anndata as ad
import numpy as np
import yaml
from biopack.common import ROOT,sha256,read_json,write_json
from biopack.validation import validate_inputs

OUT=Path('D:/BioPack/paper-knowledge-20261124')

def main():
    data=OUT/'data';data.mkdir(exist_ok=True)
    source=ROOT/'examples/data/real';original=ad.read_h5ad(source/'pbmc3k_raw.h5ad')
    base=read_json(source/'scrna-qc.json')
    provenance=[]
    for label,start in [('a',0),('b',128)]:
        selected=original[start:start+96,:].copy()
        features=np.flatnonzero(np.asarray((selected.X>0).sum(axis=0)).ravel()>0)[:768]
        selected=selected[:,features].copy();selected.layers['counts']=selected.X.copy()
        selected.obs['sample_id']='pbmc3k';selected.uns['biopack']={k:v for k,v in base['inputs']['matrix'].items() if k not in ('path','sha256','format','semantic_type','axis','layer')}
        path=data/f'pbmc-{label}.h5ad';selected.write_h5ad(path)
        provenance.append({'path':path.name,'sha256':sha256(path),'shape':list(selected.shape),'selection':f'cells [{start}:{start+96}], first 768 genes nonzero in these cells; no labels','source_sha256':sha256(source/'pbmc3k_raw.h5ad')})
        for operation,filename in [('qc','scrna-qc.json'),('normalize','scrna-normalize.json')]:
            req=read_json(source/filename);req['inputs']['matrix'].update(path=path.name,sha256=sha256(path));req['execution']['timeout_seconds']=240
            if operation=='qc':req['parameters'].update(min_counts=100,min_genes=50)
            request=data/f'{operation}-{label}.json';write_json(request,req);validate_inputs(req,data)
    write_json(data/'provenance.json',{'source':read_json(source/'scrna-data-provenance.json')['source'],'datasets':provenance,'scope':'Real PBMC technical smoke/fidelity data, not either paper original cohort; no biological result reproduction or full-scale performance claim'})
    contracts=['cell_qc/rna_counts@1.0.0','expression_normalization/library_log1p@1.0.0']
    config={'model':{'provider':'codex','model':'gpt-6-astra','max_calls':10,'timeout_seconds':420},'interfaces':{'version':'1.0.0','mode':'defaults','contracts':[],'preferred_contracts':contracts},'base_image':'biopack/core:0.2.0','max_repairs':2,'build_timeout_seconds':900,'sif_builder_image':'biopack/sif-builder:1.5.5','sif_tmpfs_mb':4096,'export':True,'register':True,'python_environment':'isolated'}
    (OUT/'config.yaml').write_text(yaml.safe_dump(config,allow_unicode=True),encoding='utf8')
    for case in ('analysis','wet_dry'):
        manifest={'sources':[{'id':case+'_paper','kind':'pdf','path':f'papers/{case}.pdf'}],
          'goal':f'这是应用研究论文的开发验收。仅封装文中实际使用的 Scanpy RNA counts 质控与 library-size normalization + log1p 的准备流程；两个共同 contract 是内部接口边界，在方法使用说明中作为一个准备流程呈现。明确排除本轮构建其他软件和其他 Scanpy 功能，但把论文完整计算流程、版本、资源缺口写入说明，绝不能称整篇论文已复现。使用知识库验证的论文版本及同一句中明确给出的 NumPy/pandas 版本。两个不同论文来源独立构建，不合并依赖；能力 ID 前缀用 {case}。原始代码的可执行入口和每个预处理必须有来源证据。测试参数按公共请求，不能声称是原论文全部参数。',
          'target':{'os':'linux','architecture':'amd64','device':'cpu','offline':True},'follow_paper_repositories':False,
          'method_knowledge':{'enabled':True,'catalog_file':'knowledge-from-excel.json','methods':['Scanpy'],'max_repositories':1},
          'validation_requests':{contracts[0]:['data/qc-a.json','data/qc-b.json'],contracts[1]:['data/normalize-a.json','data/normalize-b.json']}}
        (OUT/f'{case}-sources.yaml').write_text(yaml.safe_dump(manifest,allow_unicode=True,sort_keys=False),encoding='utf8')
    write_json(OUT/'trial-protocol.json',{'trial_type':'development; explicitly scoped computational preparation, not whole-paper reproduction','selection':'Two non-method research papers with explicit historical Scanpy versions: public-cohort analysis and organoid experiments with dry analysis','comparisons':{'qc':'IDs and detected genes and keep exact; total counts rtol=0 atol=0','normalization':'IDs exact; values rtol=1e-6 atol=1e-8; sparse difference without dense conversion'},'reference_script_sha256':sha256(ROOT/'evaluation/paper_knowledge_reference.py'),'data':provenance,'random_seed':17,'model':'gpt-6-astra','model_max_calls_per_paper':10,'max_repairs_per_capability':2,'manual_adapter_edits_allowed':False,'stop':'Budget exhaustion or unresolved source/assets/version/algorithm conflict; preserve failed attempts','limitations':['Both trials exercise Scanpy; not evidence for all methods in either paper','PBMC technical dataset differs from the papers biological cohorts','No publication holdout; no timing/cost baseline comparison']})
    print(OUT)

if __name__=='__main__':main()

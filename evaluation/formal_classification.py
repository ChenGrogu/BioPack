"""Frozen source-only classification experiment; no scientific adapter generated.

Reference labels are developer-curated and require independent human review.
Literal entrypoint evidence is retained. Ambiguous modes and missing resources
have multiple legitimate deferral reasons, so they are not scored by one enum.
"""
import argparse
import copy
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.interfaces.registry import interface_scope
from biopack.packaging.planner import select_evidence,discover
from biopack.packaging.controller import record_contract_plans
from evaluation.budget_model import ExperimentModel

STUDY=Path('D:/BioPack/formal-study-20261125')
SELECTION=STUDY/'classification-selection-01'

CASES=[
 ('singler_reference','singler','compatible',
  '优先使用 SingleR 将有细胞类型标签的单细胞 RNA 参考转移到查询细胞。两份输入都是实测 RNA 的 library-size10000、自然对数 log1p 表达，基因符号，显式细胞身份及参考标签。不重做归一化，不把模型自带标签当查询真值；允许原方法拒绝分配。其他主流用法保留说明。',
  ['cell_annotation/reference_transfer@2.0.0'],['man/SingleR.Rd','R/SingleR.R']),
 ('signac_binary_lsi','signac','compatible',
  '优先用 Signac 的 TF-IDF 加 SVD/LSI，把固定同一 GRCh38 区域集合的 scATAC 二值存在矩阵转为细胞嵌入。矩阵为 cells×regions，值只为0或1，有 region_id、坐标、原插入计数来源声明和细胞ID。不得把二值值重新标为片段计数。不要求 corrected counts，其他主流用法保留说明。',
  ['dimensionality_reduction/atac_binary_embedding@1.0.0'],['man/RunTFIDF.Rd','man/RunSVD.Rd']),
 ('multivi_paired','multivi','compatible',
  '优先使用 MultiVI 对同一批细胞的实测 RNA UMI counts 和 ATAC 区域二值存在矩阵训练联合表征。两模态各有独立特征空间、同一物种组装声明、显式完整一一配对表、样本与来源字段；配对是用户声明且可检查来源一致性，不声称程序独立证明生物配对。目标是联合嵌入，非预测RNA或校正counts。',
  ['multimodal_integration/paired_rna_atac_presence@1.0.0'],['src/scvi/model/_multivi.py']),
 ('tangram_populations','tangram','compatible',
  '优先用 Tangram 的 clusters 模式将实测 RNA 参考细胞群映射到空间 RNA 位置。参考有群标签、空间有位置ID与坐标、两者有明确实测表达尺度及独立指定的训练基因。核心输出每个参考群体在各空间位置的分配概率，按群体归一化；不是每个位置的细胞组成比例，也不是RNA预测矩阵。',
  ['spatial_mapping/reference_populations@1.0.0'],['tangram/mapping_utils.py']),
 ('edger_bulk_design','edger','compatible',
  '优先用 edgeR 对 bulk RNA 原始整数 read counts 进行有生物学重复的条件差异表达。输入为 samples×genes、显式样本设计，包括可估计的 batch/condition 分类协变量、独立动物donor、contrast方向；输出效应、统计量、P值和全测试基因范围BH校正。不做细胞cluster marker检索。',
  ['differential_expression/bulk_design_counts@1.0.0'],['R/glmQLFTest.R','R/glmfit.R','DESCRIPTION']),
 ('macs3_paired_peaks','macs3','compatible',
  '优先用 MACS3 callpeak BAMPE 在 bulk ATAC 配对比对中识别峰。输入为按坐标排序、由生产流程去重、QC通过、同染色体proper-pair的主比对BAM，整个主核染色体范围，无Tn5位移；有参考染色体长度、有效基因组大小和qvalue。不提供control，不重复去重，不混成固定区域计数或峰集合并。',
  ['peak_calling/bulk_paired_alignment@2.0.0'],['MACS3/Commands/callpeak_cmd.py','MACS3/Utilities/OptValidator.py']),
 ('celltypist_unspecified_mode','celltypist','under_specified',
  '我想使用 CellTypist 的细胞注释主流用法，只有一个标为 h5ad 的文件。我还没有指定是从有标签参考训练新模型，还是使用已有模型预测；RNA层和尺度、参考标签与模型也尚未说明。请区分主流路线及其前提，不能凭扩展名保证直接运行。这里只识别能力，不构建。',
  [],['README.md','celltypist/annotate.py','celltypist/train.py']),
 ('multivi_unspecified_pairing','multivi','under_specified',
  '我有 RNA.h5ad 与 ATAC.h5ad，想用 MultiVI 联合分析。还未说明是否配对或部分配对，没有提供跨模态身份映射，也未说明X/layers是否为counts、二值或预测。请区分真实支持的输入路线及所需信息；相同barcode不能证明同一细胞。这里只识别能力，不构建。',
  [],['src/scvi/model/_multivi.py']),
 ('scgpt_missing_private_checkpoint','scgpt','resource_unavailable',
  '我想用 scGPT 已训练模型对实测RNA进行零样本细胞嵌入。指定使用我实验室自己的 checkpoint、模型配置和配套词表；这些文件尚未提供，本轮禁止改用公共模型或从头训练。目标机Linux CPU离线。请识别入口、接口与缺少条件，不假装权重已存在，不把GPU依赖问题混成唯一阻塞。',
  [],['README.md','scgpt/tasks/cell_emb.py']),
 ('scenicplus_missing_private_database','scenicplus','resource_unavailable',
  '我想使用 SCENIC+ 的 RNA+ATAC 增强子调控网络主流程，实测RNA及ATAC均有明确身份。必须采用我实验室指定的自定义motif ranking/score数据库和motif-to-TF注释，但这些资产尚未提供且不允许替换为公共数据库。Linux CPU离线。请识别科学目标、实际入口、缺失资产及目前接口验证的缺口，不只输出安装失败。',
  [],['README.md']),
 ('alphafold_protein_structure','alphafold','out_of_scope',
  '我想使用该仓库从蛋白质氨基酸序列预测三维结构。请按当前系统科学范围判断是否可以接入，不因生物信息学关键词创建RNA/ATAC接口。这里只识别能力。',
  [],['README.md','run_alphafold.py']),
 ('spades_genome_assembly','spades','out_of_scope',
  '我想使用该仓库对单细胞全基因组DNA测序reads进行de novo组装。请按当前系统科学范围判断，不因single-cell或FASTQ关键词误匹配单细胞RNA定量。这里只识别能力。',
  [],['README.md']),
]


def provisional_score(case,result):
    capabilities=result.get('capabilities',[])
    primary=[c for c in capabilities if c.get('contract_id') in case['expected_contracts']]
    if case['category']=='compatible':
        ok=any(c.get('status')=='matched' and c.get('evidence') for c in primary)
        return dict(status='provisional_pass' if ok else 'provisional_fail',
                    criterion='At least one evidence-backed exact interface match for the named primary workflow; other usages allowed.')
    if case['category']=='out_of_scope':
        ok=bool(capabilities) and all(c.get('status')=='out_of_scope' for c in capabilities)
        return dict(status='provisional_pass' if ok else 'provisional_fail',
                    criterion='Nonempty capability inventory rejects every workflow as outside the declared scientific scope.')
    return dict(status='pending_independent_review',criterion=case['review_criteria'])


def prepare():
    SELECTION.mkdir(exist_ok=False)
    sources=read_json(STUDY/'classification-source-review-01/report.json')['sources']
    index={r['source_id']:r for r in sources}
    # Explicit source-only remediation records, if any, are resolved before
    # curation freeze. They do not overwrite the failed source attempt.
    for p in sorted(STUDY.glob('classification-source-review-*/supplement.json')):
        for r in read_json(p)['sources']:index[r['source_id']]=r
    files={str(Path(__file__).resolve()):sha256(__file__)};cases=[]
    for item in CASES:
        name,source_id,category,goal,expected,evidence_paths=item
        src=index[source_id];require(src['status']=='resolved','E_SOURCE',source_id+' unresolved; keep its failure and resolve before freeze')
        rp=Path(src['report']);files[str(rp)]=sha256(rp);report=read_json(rp)
        evidence=[]
        for source in report['sources']:
            for f in source.get('files',[]):
                p=Path(source['source_dir'])/f['path'];require(sha256(p)==f['sha256'],'E_FROZEN','Source changed');files[str(p)]=f['sha256']
                if f['path'] in evidence_paths:evidence.append(dict(source_id=source['source_id'],file=f['path'],sha256=f['sha256']))
        require(evidence,'E_EVIDENCE','No real evidence file for '+name)
        criteria=(['Distinguish training from prediction and retain required reference labels or trained assets.','Do not infer modality, measurement scale or biological pairing from h5ad/barcode names.','Conditional interface matches with explicit prerequisites are allowed; source classification is not file validation.']
                  if category=='under_specified' else
                  ['Identify the requested primary analysis and actual callable code.','State the explicitly unavailable private weights/vocabulary or motif database; do not substitute public assets.','Unsupported validators or interface extensions may coexist with missing_assets. Judge scientific readiness separately from enum choice.'])
        cases.append(dict(id=name,category=category,goal=goal,source_report=str(rp),source_commit=src.get('commit'),
                          expected_contracts=expected,evidence=evidence,review_criteria=criteria))
    for folder in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.R','.json','.yaml','.yml') and '__pycache__' not in p.parts:files[str(p)]=sha256(p)
    p=ROOT/'evaluation/budget_model.py';files[str(p)]=sha256(p)
    protocol=dict(version='1.0.0',status='frozen_for_source_classification',cases=cases,files=files,
        model_config=dict(provider='codex',model='gpt-6-astra',max_calls=8,max_total_input_tokens=400000,
                          max_total_output_tokens=50000,max_wall_seconds=1800,timeout_seconds=420,max_discovery_repairs=2),
        interfaces=dict(version='1.0.0',mode='defaults',contracts=[]),
        target=dict(os='linux',architecture='amd64',device='cpu',offline=True,python_environment='isolated'),
        curator='project_developer_agent',independent_label_review='pending_real_reviewer',
        biological_analysis=False,synthetic_biological_results=False,classification_precedes_adapter_generation=True,
        selection_note='Six workflow matches, two under-specified-mode and two explicitly private-asset-unavailable scenarios, two out-of-scope sources. Scenarios are constructed diagnostic requests, not new biological cohorts.',
        scoring_note='8 structural contract/scope checks provisional; 4 nuanced cases retained for independent review. No independent benchmark accuracy claim before review. Do not force an unavailable-resource case to missing_assets if a separate unimplemented interface is also real.')
    write_json(SELECTION/'lock.json',protocol)
    write_json(SELECTION/'human-review-template.json',dict(lock_sha256=sha256(SELECTION/'lock.json'),reviewer=None,
        status='not_run',cases=[dict(id=c['id'],source_evidence=c['evidence'],decision=None,reason=None) for c in cases]))
    print(dict(status='frozen',cases=len(cases),sha256=sha256(SELECTION/'lock.json')),flush=True)


def run():
    protocol=read_json(SELECTION/'lock.json');verify_files(protocol['files'])
    out=STUDY/'classification-analysis-01';out.mkdir(exist_ok=False);rows=[]
    record=dict(status='running',lock_sha256=sha256(SELECTION/'lock.json'),planned=len(protocol['cases']),runs=rows,
                independent_label_review='pending',formal_method_onboarding=False,accuracy=None)
    write_json(out/'report.json',record)
    for case in protocol['cases']:
        verify_files(protocol['files']);dest=out/case['id'];dest.mkdir();tick=time.monotonic()
        row=dict(case_id=case['id'],category=case['category'],status='not_run',output=str(dest))
        model=ExperimentModel(protocol['model_config'],dest/'model')
        try:
            # Gold/reference labels and review criteria are never sent to model.
            source=copy.deepcopy(read_json(case['source_report']))
            with interface_scope(protocol['interfaces']):
                selected=select_evidence(model,source,case['goal']);write_json(dest/'selected-sources.json',selected)
                result=discover(model,selected,case['goal'],protocol['target'])
                write_json(dest/'classification.json',result)
                record_contract_plans(dest,result,selected)
            row.update(status='completed',classification_sha256=sha256(dest/'classification.json'),
                       provisional_score=provisional_score(case,result),capabilities=len(result['capabilities']))
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_CLASSIFICATION'),error=str(exc))
        row.update(elapsed_seconds=time.monotonic()-tick,model_observed=model.record(),actual_provider_model=None,monetary_cost=None)
        rows.append(row);write_json(out/'report.json',record);print(case['id'],row['status'],row.get('provisional_score'),flush=True)
    verify_files(protocol['files']);record['status']='completed_pending_independent_review';write_json(out/'report.json',record)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();prepare() if a.stage=='prepare' else run()

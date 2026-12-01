"""Write the human handoff from completed evidence, retaining older checkpoints."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import json, hashlib

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts/gpb-capability-execution-20261130'
BASE=Path('D:/BioPack/gpb-capability-study-20261130')

def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def linked(ref):
    p=Path(ref['path'])
    assert hashlib.sha256(p.read_bytes()).hexdigest()==ref['sha256']
    return read(p)

def main():
    accept=read(ART/'completion-01/acceptance.json')
    assert accept['status']=='passed_local_capability_delivery'
    summary=linked(accept['methods']['summary']);index=linked(accept['methods']['image_index'])
    manuscript=ROOT/'manuscript/capability-20261130-final-01'
    assert read(manuscript/'report.json')['status']=='assembled_evidence_linked_manuscript_draft'
    assert read(manuscript/'word-validation-02.json')['status']=='passed_structural_validation'
    assert summary['complete']==14 and index['verified_method_deliveries']==14
    states=Counter(x['status'] for x in summary['attempts'])
    rows=['| 类别 | 方法及实际版本 | 本轮主要用法 |','|---|---|---|']
    for row in index['methods']:
        rows.append(f"| {row['group']} | {row['method']} {row['version']} | {row['workflow']} |")
    target=ROOT/'docs/gpb-capability-final-20261130.md'
    body=f'''# BioPack 本轮实验与投稿材料交付

更新：2026-11-30。固定范围内的 **六类14个工作流已全部完成**，两篇论文的选定分析路线也均完成。单细胞基础模型、人工封装对照不在本轮范围，不作为剩余任务。

这是开发后可运行能力的 **14/14**，包含既有实现、开发修复和环境复用；不是未见方法从零全自动成功率。每个方法的实际输入、Docker、原生SingularityCE、独立原方法比较和独立启动器状态分别列出。论文案例各使用两份完整公开输入，代表选定计算路线，不代表整篇论文复现。

## 方法、镜像和直接运行

{chr(10).join(rows)}

14个方法包对应 **{index['unique_oci_images']}个不同OCI环境**。软件清单记录实际版本，镜像文件已重新核对SHA256；共享环境按真实镜像标识去重。完整目录、主要用法和各自的Docker/Singularity命令见[方法运行索引](D:/BioPack/gpb-capability-study-20261130/method-delivery-index-02/RUN-METHODS.md)，机器索引为同目录的[index.json](D:/BioPack/gpb-capability-study-20261130/method-delivery-index-02/index.json)。

离线目标为Linux x86_64。复制整个方法目录后，按其`WORKFLOW.md`和示例请求运行；不能只复制bundle.json或将其他分析类型的h5ad直接当成合法输入。资产、数据尺度、身份和请求校验值需满足对应标准。已准备的方法运行不需要大模型账户。

两篇案例的完整包：

- [近期论文bulk RNA路线](D:/BioPack/gpb-capability-study-20261130/portable-recent-paper-02/WORKFLOW.md)：edgeR 4.0.2；完整31个培养物×19,417基因，以及完整16培养物治疗队列。预备环境下来源提交到验证完成673.500秒。未公开的其他scRNA/pseudobulk细节仍列为缺失。
- [2020年论文单细胞路线](D:/BioPack/gpb-capability-study-20261130/portable-historical-paper-02/WORKFLOW.md)：Scanpy 1.4.3和原R Harmony；完整8,569细胞输入及完整第四供体1,303细胞输入。SIF失败后的独立交付恢复耗时628.391秒，该数值不是从零封装耗时。

## 源码、安装和证据

- [工程源码、wheel和校验值](D:/BioPack/gpb-capability-study-20261130/candidate-source-04/delivery.json)：隔离候选 **0.8.4rc16**，1,274个源码文件；949项软件检查、独立wheel安装及真实方法包登记检查通过。生产0.8.3、已有用户任务和旧方法包没有被覆盖。
- [安装和网页使用](capability-quickstart-20261130.md)：候选可使用独立状态目录和8766端口；已有8765服务保持现状。
- [最终分层验收](../artifacts/gpb-capability-execution-20261130/completion-01/acceptance.json)、[14方法表](../artifacts/gpb-capability-execution-20261130/capability-summary-08/methods.csv)、[全部尝试](../artifacts/gpb-capability-execution-20261130/capability-summary-08/attempts.csv)、[阶段计时](../artifacts/gpb-capability-execution-20261130/capability-summary-08/timings.csv)。
- [同请求复用记录](../artifacts/gpb-capability-execution-20261130/reuse-supplement-01/report.json)：两个任务各3方法×3输入×2运行时，共36项通过。原增量为20次新执行和16项复用结果；本轮核验不算新增运行，也不扩大14方法分母。
- [实验补充归档](D:/BioPack/gpb-capability-study-20261130/study-delivery-03/delivery.json)：代码、输入收据、全部失败日志、结果检查、作图数据及稿件。大型真实输入和镜像保留在方法索引指定的D盘目录，不塞入源码包；同盘硬链接不构成独立备份。

本轮跟进汇总保留 **{summary['attempt_rows']}条接入、前置检查或恢复记录**：{states['failed']}条失败、{states['passed_complete_workflow']+states['passed_selected_paper_route']}条通过、{states['cancelled_before_source_submission']+states['cancelled_before_execution']}条取消。它们包含同一方法的多次开发尝试和恢复，不能直接作为自动成功率的分母。另两次WNN原方法资源资格运行、方法包整理失败和工程安装失败独立保留。第一次WNN缺少原始report，已按原始stderr、supervisor及源码校验值补后审记录，未虚构时间。

## 稿件和图片

- [英文正文Word](../manuscript/capability-20261130-final-01/manuscript.docx)、[可编辑Markdown](../manuscript/capability-20261130-final-01/manuscript.md)、[摘要](../manuscript/capability-20261130-final-01/abstract.md)。
- [补充方法Word](../manuscript/capability-20261130-final-01/supplementary-methods.docx)、[方法表Word](../manuscript/capability-20261130-final-01/table1.docx)、[图注](../manuscript/capability-20261130-final-01/figure-captions.md)、[参考文献](../manuscript/capability-20261130-final-01/references.bib)。
- [图1：保留已选框架](../figures/gpb-20261129-original-editable/BioPack_original_editable_text.svg)。原底图及可编辑文字未重画。
- [图2：方法覆盖、耗时和可运行比例](../figures/gpb-capability-20261130/figure2-final-01/figure2.pdf)。
- [图3：两篇论文选定路线与实际输出](../figures/gpb-capability-20261130/figure3-final-03/figure3.pdf)。图2/3同目录提供SVG、600 dpi PNG/TIFF、作图代码对应记录及原始图表数据。

Word通过结构检查；未使用Word/LibreOffice进行分页视觉验收，最终期刊排版由作者复核。正文不声称优于其他Agent，也不把原方法一致性写成生物学准确率提高。

## 保留的边界与投稿前事项

Singularity证据来自非root、断网Linux helper中的原生SingularityCE，直接目标HPC和Apptainer没有在本轮验证。目录95个profile仍为draft，实际方法通过不将全部目录提升为validated。历史MultiVI比较失败保留，后续独立冻结复跑通过另列；近期论文没有公开的路线细节和未测费用不补造。

本轮不再增加方法实验。投稿前需要作者姓名/单位/贡献、资助与利益冲突、许可证和永久公开地址，以及作者内容审阅和GPB最终版式核对；见[投稿清单](../manuscript/capability-20261130-final-01/submission-items.md)。
'''
    with target.open('x',encoding='utf8') as stream:stream.write(body)
    checkpoint='**2026-11-30 最终交付：** 六类14/14选定工作流、2/2篇论文选定路线已完成；最终镜像文件校验和分层验收通过。隔离工程候选0.8.4rc16通过949项软件检查及独立安装，生产0.8.3未替换。这里是开发后可运行比例，不是全自动成功率；失败记录、HPC/Apptainer未验证和目录draft状态均保留。[完整交付入口](gpb-capability-final-20261130.md)。\n\n'
    for name in ('delivery-status.md','engineering-release.md'):
        p=ROOT/'docs'/name;s=p.read_text(encoding='utf8');head,rest=s.split('\n',1)
        p.write_text(head+'\n\n'+checkpoint+rest.lstrip('\n'),encoding='utf8')
    p=ROOT/'docs/capability-completion-20261130.md';s=p.read_text(encoding='utf8');head,rest=s.split('\n',1)
    p.write_text(head+'\n\n'+checkpoint+'## 以下为按时间保留的历史检查点\n\n'+rest.lstrip('\n'),encoding='utf8')
    p=ROOT/'docs/manuscript-outline.md';s=p.read_text(encoding='utf8')
    old='当前汇总为13/14项完整方法能力，deepTools已完成。剩余WNN和历史论文SIF补验以终态为准，排队、运行中或仅构建不能计通过。'
    assert old in s
    history=ROOT/'docs/history/manuscript-outline-before-terminal-handoff-20261130.md'
    with history.open('x',encoding='utf8') as stream:stream.write(s)
    s=s.replace(old,'最终分层验收为14/14项方法能力与2/2篇论文选定路线。方法包镜像校验、最终图2/3和英文稿已完成，入口见[最终交付](gpb-capability-final-20261130.md)。')
    s=s.replace('完成后生成只读的方法/尝试/计时表，核对镜像和文件标识，再作图并替换摘要与结果正文。','已由最终快照生成方法/尝试/计时表、镜像索引、图和正文。')
    p.write_text(s,encoding='utf8')
    print(target)

if __name__=='__main__':main()

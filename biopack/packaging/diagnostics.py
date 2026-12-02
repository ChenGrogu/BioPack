"""Actionable failure summaries derived from actual evidence, never invented success."""
from biopack.common import write_json

LABELS = {
    'missing_assets': ('必需资源尚未准备', '核实该步骤实际需要的模型、motif 或参考库，固定版本和校验值后再构建。'),
    'needs_contract_extension': ('现有接口缺少对应分析模式', '为缺少的科学步骤定义并验证可复用接口；不能修改现有接口来假装完整支持。'),
    'unsupported_task': ('该接口的执行验证尚未完成', '补齐该 profile 的内容校验和测试数据后再接入方法。'),
    'incompatible_profile': ('输入条件或目标环境不兼容', '按原方法的真实输入、统计单位和设备要求选择模式，不能靠格式转换消除科学差别。'),
    'ambiguous_profile': ('需要区分分析模式', '区分 RNA-only、RNA+scATAC、RNA+bulk ATAC 等输入路线，再为选定路线准备数据。'),
    'unknown_task': ('尚未识别到合适任务', '检查真实代码入口与核心输出，再检索或提出接口草案。'),
    'out_of_scope': ('能力超出当前 RNA/ATAC 范围', '保留来源记录，不扩展当前验收范围。'),
}


def diagnose(classification, sources=None, state=None):
    sources = sources or {}
    records = sources.get('sources', [])
    blockers = []
    if (state or {}).get('error',{}).get('code')=='E_RUNTIME_HOST':
        blockers.append({'kind':'runtime_host','title':'容器宿主环境需要恢复','detail':state['error']['message'],'next_step':'查看 storage-preflight.json 和运行日志，检查实际 Docker 数据盘、输出盘及目录挂载。恢复后再启动封装。'})
    for source in records:
        if source.get('status') == 'failed':
            blockers.append({'kind': 'source_fetch', 'title': '来源获取失败', 'source_id': source['source_id'], 'detail': source.get('error', {}).get('message', ''), 'next_step': '检查仓库可访问性、版本和下载预算后重试；这不等于方法缺少模型资产。'})
    paper_only = bool(records) and all(s.get('kind') != 'repository' or s.get('status') != 'resolved' for s in records)
    if paper_only:
        blockers.append({'kind': 'source_resolution', 'title': '尚未获取论文对应代码', 'detail': '当前证据中没有成功固定版本的仓库。论文宣称不能代替真实可调用入口。', 'next_step': '新任务会自动追踪论文中明确标注的代码链接；也可以补充仓库地址。'})
    capabilities = classification.get('capabilities', [])
    if not capabilities:
        blockers.append({'kind': 'unknown_task', 'title': '尚未找到可封装能力', 'detail': '本次结果没有能力记录，不能视为已就绪。', 'next_step': '检查来源是否包含真实实现以及模型与来源读取日志。'})
    for capability in capabilities:
        status = capability['status']
        if status == 'matched':
            result = (state or {}).get('capabilities', {}).get(capability['capability_id'], {})
            if result.get('status') in ('failed', 'blocked'):
                host = result.get('error', {}).get('code') == 'E_RUNTIME_HOST' or bool((state or {}).get('runtime_blocked'))
                blockers.append({'kind': 'runtime_host' if host else 'execution', 'title': '容器宿主环境需要恢复' if host else '匹配后构建或执行未通过', 'capability_id': capability['capability_id'], 'detail': result.get('error', {}).get('message', result.get('reason', '见运行记录')), 'next_step': '检查 Docker 服务、磁盘空间和目录挂载；恢复后新建有记录的任务。系统已停止模型修复，保留原适配器和失败日志。' if host else '查看该步骤的构建、依赖和运行日志，不更改冻结的科学验证器。'})
            continue
        title, action = LABELS.get(status, ('能力尚未就绪', '查看来源证据与具体缺口。'))
        blockers.append({'kind': status, 'title': title, 'capability_id': capability['capability_id'], 'name': capability['name'], 'entrypoint': capability.get('entrypoint'), 'detail': capability['rationale'], 'next_step': action})
    matched = sum(c['status'] == 'matched' for c in capabilities)
    return {'status': 'blocked' if blockers else 'ready_for_execution', 'summary': f'识别 {len(capabilities)} 个分析步骤，{matched} 个匹配可执行接口，{len(blockers)} 项条件待解决。单个步骤通过不代表完整方法已完成。', 'blockers': blockers, 'repository_discovery': sources.get('repository_discovery', []), 'sources': [{k: s.get(k) for k in ('source_id','kind','status','original','commit','warnings')} for s in records], 'completion_policy': 'All requested workflow steps must be independently supported and validated; partial success never counts as a complete method.'}


def write_diagnostics(folder, classification, sources, state=None):
    report = diagnose(classification, sources, state)
    from .readiness import readiness
    report['readiness'] = readiness(classification, sources, state)
    write_json(folder / 'diagnostics.json', report)
    # These are evidence-backed proposals, not executable/validated contract registrations.
    proposals = [c for c in classification.get('capabilities', []) if c['status'] in ('needs_contract_extension','unknown_task')]
    for cap in proposals:
        write_json(folder / 'task_proposals' / (cap['capability_id'] + '.json'), {'lifecycle': 'draft', 'registration': 'not_registered', 'capability': cap, 'definition_gaps': ['Common input/output and parameter schemas must be independently defined', 'Content validators and positive/negative fixtures missing', 'Workflow connections and compatibility not validated'], 'executable': False})
    return report

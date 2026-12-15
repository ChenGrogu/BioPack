"""A method owns many usages and many immutable delivery versions."""
from pathlib import Path
from pydantic import Field
from biopack.common import read_json
from biopack.method_docs import source_identity, method_id, manual_markdown
from biopack.web import library
from biopack.interfaces.registry import interface_scope
from biopack.common import contract
from urllib.parse import urlsplit,parse_qs
import re


def display_title(bundle,identity,fallback):
    """Use declared source/package names instead of adapter operation IDs."""
    tool=bundle['tool'];original=tool.get('original_package') or {}
    if not identity.startswith('tool:'):
        parsed=urlsplit(identity);parts=parsed.path.strip('/').split('/')
        if parsed.hostname in ('github.com','www.github.com') and len(parts)>1:return parts[1]
        if parsed.hostname=='bioconductor.org' and 'packages' in parts:return parts[-1]
        if parsed.hostname=='pypi.org' and len(parts)>1:return parts[1]
        if 'package' in parse_qs(parsed.query):return parse_qs(parsed.query)['package'][0]
    if original.get('name'):return original['name']
    entry=tool.get('original_entrypoint','').split(';')[0].split()[0] if tool.get('original_entrypoint') else ''
    if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',entry):return entry
    return fallback


def measured_method_version(bundle,title):
    """Only display a package version measured in this delivery's inventory."""
    normalize=lambda value:re.sub(r'[-_.]+','-',str(value)).lower()
    inventory=bundle.get('software_inventory') or {}
    for field in ('python_packages','r_packages'):
        packages=inventory.get(field) or {}
        if not isinstance(packages,dict):continue
        for name,value in packages.items():
            if normalize(name)==normalize(title) and isinstance(value,str):return value
    return None


class MethodOrganization(library.Organization):
    preferred_tool: str = Field(default='',max_length=150)
    preferred_usage: str = Field(default='',max_length=80)


def inventory(store):
    groups={}; metadata=store.library_metadata()
    for row in library.inventory(store):
        bundle=read_json(row['_bundle_path'])
        identity=source_identity(bundle['tool'].get('source',{})) or 'tool:'+row['tool_id']
        key=method_id(identity)
        if key not in groups:
            old=row['organization']
            groups[key]={'method_id':key,'identity':identity,'default_title':display_title(bundle,identity,row['default_title']),
                'organization':metadata.get('method:'+key,metadata.get('method:'+method_id('tool:'+row['tool_id']),{**old,'preferred_tool':''})),
                'capabilities':[],'domains':[],'tasks':[],'manuals':[],'created':row['created']}
        group=groups[key]
        with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
            spec=contract(row['contract_id'])
            from biopack.web.data_prep import expanded_schema
            usage={'inputs':spec['inputs'],'input_schema':expanded_schema(spec['input_schema']),
                   'parameters':expanded_schema(spec['parameter_schema']),'outputs':spec['outputs'],'entrypoint':bundle['tool'].get('entrypoint')}
            names=spec.get('name',{})
            usage['name']=names if isinstance(names,dict) else {'en':str(names),'zh':str(names)}
        examples=library.examples(Path(row['_bundle_path']),bundle)
        if examples:usage['example_request']=read_json(examples[0]['path'])
        group['capabilities'].append({**library.public(row),'usage':usage,
            'software_version':measured_method_version(bundle,group['default_title'])})
        group['domains']=list(dict.fromkeys(group['domains']+row['domains']))
        group['tasks']=list(dict.fromkeys(group['tasks']+[row['task_id']]))
        path=Path(row['_bundle_path'])
        manuals=[]
        if row['job_id']:manuals.append(store.root/'jobs'/row['job_id']/'output/method-manual.json')
        # CLI-built/recovered deliveries are not necessarily web jobs.
        if path.parent.parent.name=='methods':manuals.append(path.parents[2]/'method-manual.json')
        for manual in dict.fromkeys(manuals):
            if manual.is_file():
                for record in read_json(manual).get('methods',[]):
                    if record['method_id']==key and record not in group['manuals']:group['manuals'].append(record)
    for group in groups.values():
        supplemental=store.root/'method-manuals'/(group['method_id']+'.json')
        if supplemental.is_file():
            extra=read_json(supplemental)
            if extra.get('method_id')==group['method_id'] and extra.get('identity')==group['identity']:
                group['manuals']=[extra]+[m for m in group['manuals'] if m!=extra]
        preferred=group['organization'].get('preferred_tool','')
        group['usages']=merged_usages(group['manuals'],group['capabilities'])
        priority=group['organization'].get('preferred_usage','')
        group['usages'].sort(key=lambda u:u['usage_id']!=priority)
        order={c['capability_id']:i for m in group['manuals'] for i,c in reversed(list(enumerate(m.get('capabilities',[]))))}
        group['capabilities'].sort(key=lambda c:(c['tool_id']!=preferred,order.get(c['tool_id'],999),-c['created']))
        group['tool_count']=len({c['tool_id'] for c in group['capabilities']})
        group['function_count']=len({f['entrypoint'] for m in group['manuals'] for f in m['api']['functions']})
        # Existing successful usages remain usable even if full-method coverage is incomplete.
        group['coverage']='partial' if any(m['api'].get('truncated') for m in group['manuals']) or group['function_count']>group['tool_count'] else 'see_individual_validation'
    return sorted(groups.values(),key=lambda m:m['created'],reverse=True)


def studio_inventory(store, images):
    """Join import history for display only. Recommendations and execution use inventory()."""
    delivered = inventory(store)
    if not images:
        return delivered
    groups = {group['method_id']: group for group in delivered}
    metadata = store.library_metadata()
    for image in images:
        upstream = re.sub(r'^https?://(?:www\.)?github\.com/', 'https://github.com/', image['upstream'], flags=re.I)
        identity = source_identity({'url': upstream}) or 'docker.io/' + image['repository']
        key = method_id(identity)
        if key not in groups:
            groups[key] = {
                'method_id': key, 'identity': identity, 'default_title': image['name'],
                'organization': metadata.get('method:' + key, MethodOrganization().model_dump()),
                'capabilities': [], 'domains': [], 'tasks': [], 'manuals': [], 'usages': [],
                'tool_count': 0, 'function_count': 0, 'coverage': 'environment_only',
                'created': image['imported_at'],
            }
        group = groups[key]
        group.setdefault('base_images', []).append(image)
        group['domains'] = list(dict.fromkeys([*group['domains'], *image['domains']]))
    return sorted(groups.values(), key=lambda g: max(
        [g['created'], *(item['imported_at'] for item in g.get('base_images', []))]), reverse=True)


def merged_usages(manuals,capabilities):
    """Presentation overrides must not hide subsequently registered deliveries."""
    usages={}
    for manual in reversed(manuals):
        for usage in manual.get('usages',[]):
            prior=usages.get(usage['usage_id'],{})
            usages[usage['usage_id']]={**usage,'capability_ids':list(dict.fromkeys(
                prior.get('capability_ids',[])+usage.get('capability_ids',[])))}
    described={key for usage in usages.values() for key in usage['capability_ids']}
    for manual in manuals:
        described.update(c['standard_tool_id'] for c in manual.get('capabilities',[])
                         if c.get('standard_tool_id') and c['capability_id'] in described)
    remaining=list(dict.fromkeys(c['tool_id'] for c in capabilities if c['tool_id'] not in described))
    if usages and remaining:
        usages['other-delivered-usages']={'usage_id':'other-delivered-usages','name':'其他已封装用法',
            'goal':'现有手册尚未归入主流流程的已交付用法；按各自输入输出规范运行。',
            'input_summary':'查看下方所选用法的必需输入和数据条件。','output_summary':'输出含义与验证范围见各用法。',
            'capability_ids':remaining,'modes':[],'steps':['选择已封装版本，检查输入要求后运行。']}
    return list(usages.values())


def select(store,key):
    return next((m for m in inventory(store) if m['method_id']==key),None)


def guide(method):
    images = method.get('base_images', [])
    references = ''.join(f"- {i['device']} · `{i['repository']}:{i['tag']}` · "
                         f"[使用说明](https://hub.docker.com/r/{i['repository']})\n" for i in images)
    imported = ('\n## 已导入的基础镜像\n\n' + references +
                '\n这里列出软件环境。标准接口、示例和验证结果以各封装版本为准。\n') if images else ''
    if images and not method['capabilities']:
        return '# ' + method['default_title'] + '\n' + imported
    text=manual_markdown({'methods':method['manuals']})
    heading, _, body = text.partition('\n')
    text = f"{heading} · {method['default_title']}\n\n来源标识 `{method['identity']}`\n{body}"
    text+=imported+'\n## 已封装用法与离线运行\n\n'
    for cap in method['capabilities']:
        text+=f"### {cap['task_name']}\n\n工具 `{cap['tool_id']}` · 版本 `{cap['version']}`\n\n标准接口 `{cap['contract_id']}`\n\n镜像 `{cap['image_id']}`\n\n"
        usage=cap.get('usage',{})
        text+='输入角色、必需文件与语义条件：\n\n```json\n'+__import__('json').dumps(usage.get('input_schema',{}),ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='参数类型与范围：\n\n```json\n'+__import__('json').dumps(usage.get('parameters',{}),ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='核心输出：\n\n```json\n'+__import__('json').dumps(usage.get('outputs',{}),ensure_ascii=False,indent=2)+'\n```\n\n'
        if usage.get('example_request'):
            text+='可参照的请求（请将输入路径、校验值和语义字段改成你自己的真实数据；不要只修改文件名）：\n\n```json\n'+__import__('json').dumps(usage['example_request'],ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='在镜像库选择用法，点击“使用代码”查看命令。将标准请求和引用的数据放到目标机器后执行。交付内容以该版本的文件清单为准。\n\n'
        section_start=len(text)
        text+='解压交付目录，在 Linux 中使用原样请求（路径相对请求文件）：\n\n```bash\npython3 run.py --request /data/job.json --output /results/run1 --runtime docker\npython3 run.py --request /data/job.json --output /results/run2 --runtime apptainer\npython3 run.py --request /data/job.json --output /results/run3 --runtime singularity\n```\n\n'
        text+='使用其他原生 API 前，先核对该镜像是否包含所需依赖与资产；不能仅凭函数可导入判断可以运行。依赖满足后按原文档编写 `analysis.py`，这属于原生 API 使用，不自动获得公共接口验收状态：\n\n'
        text+=f"```bash\ndocker run --rm --network none --read-only --tmpfs /tmp -v /absolute/data:/inputs:ro -v /absolute/results:/outputs --entrypoint python {cap['image_id']} /inputs/analysis.py\napptainer exec --containall --bind /absolute/data:/inputs:ro --bind /absolute/results:/outputs image.sif python /inputs/analysis.py\n```\n\n"
        if cap.get('image_format') in ('docker','sif'):
            omit=('docker run ','python3 run.py --request /data/job.json --output /results/run1 ') if cap['image_format']=='sif' else ('apptainer exec ','python3 run.py --request /data/job.json --output /results/run2 ','python3 run.py --request /data/job.json --output /results/run3 ')
            text=text[:section_start]+''.join(l for l in text[section_start:].splitlines(True) if not l.startswith(omit))
    text+='\n## 数据转换\n\n从“数据转换”上传 h5ad、CSV/TSV、RDS 或 QS，声明矩阵方向、观测模态与数值尺度。转换保留对象 ID，不执行隐式归一化、预测、配对或 ID 合并。缺少空间坐标、注释、重复或另一模态时补充真实输入，不能从文件格式推断。\n'
    from biopack.usage_docs import SLURM
    text+='\n## Slurm submission template / Slurm 提交模板\n\nSave as run-slurm.sh; choose site partition/account and resources matching your unchanged request. This is a template, not an HPC validation result.\n\n```bash\n'+SLURM+'```\n'
    return text

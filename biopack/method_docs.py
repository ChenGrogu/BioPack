"""Method-level identity and documentation, independent of capability contracts.

Only read pinned source text. Never import a third-party package on the control host.
"""
import ast
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from biopack.common import read_json, write_json, sha256


def source_identity(source):
    urls = [s.get('original','') for s in source.get('snapshots',[])] + [source.get('url','')]
    # Preserve existing GitHub identities and user organization keys.
    for url in urls:
        m = re.match(r'https://github\.com/([^/]+)/([^/#?]+)',url,re.I)
        if m: return 'https://github.com/'+m[1].lower()+'/'+m[2].removesuffix('.git').lower()
    identities = set()
    for url in urls:
        try: parts = urlsplit(url)
        except ValueError: continue
        if parts.scheme != 'https' or parts.username or parts.password: continue
        host = (parts.hostname or '').lower(); path = parts.path
        if host in ('bioconductor.org','www.bioconductor.org','bioconductor.posit.co'):
            match = re.fullmatch(r'/packages/([A-Za-z][A-Za-z0-9.]+)/?',path)
            archive = re.fullmatch(r'/packages/[^/]+/bioc/src/contrib/([A-Za-z][A-Za-z0-9.]*)_[0-9][0-9.-]*\.tar\.gz',path)
            html = re.fullmatch(r'/packages/[^/]+/bioc/html/([A-Za-z][A-Za-z0-9.]*)\.html',path)
            selected = archive or html or match
            if selected: identities.add('https://bioconductor.org/packages/'+selected[1]+'/')
        elif host == 'cran.r-project.org':
            archive = re.fullmatch(r'/src/contrib/(?:Archive/[A-Za-z][A-Za-z0-9.]*/)?([A-Za-z][A-Za-z0-9.]*)_[0-9][0-9.-]*\.tar\.gz',path)
            package = parse_qs(parts.query).get('package',[])
            name = archive[1] if archive else package[0] if len(package)==1 else ''
            if re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*',name):
                identities.add('https://cran.r-project.org/package='+name)
        elif host == 'pypi.org':
            match = re.fullmatch(r'/project/([A-Za-z0-9][A-Za-z0-9._-]*)(?:/[^/]+)?/?',path)
            if match: identities.add('https://pypi.org/project/'+re.sub(r'[-_.]+','-',match[1]).lower()+'/')
    return next(iter(identities)) if len(identities)==1 else None


def method_id(identity):
    return hashlib.sha256(identity.encode()).hexdigest()[:24]


def public_api(source_dir, limit=400):
    """Document exported Python functions with source signatures and full docstrings.

    This is documentation coverage, not evidence of execution or compatibility.
    Excludes incidental imports and private helpers, retains every local public
    function in modules exported by a package's __init__.
    """
    root=Path(source_dir); modules=set(); aliases={}
    for init in root.glob('*/__init__.py'):
        try:tree=ast.parse(init.read_text(encoding='utf-8'))
        except (OSError,SyntaxError):continue
        package=init.parent.name
        if package in ('tests','test','docs','examples'):continue
        modules.add(init)
        for node in tree.body:
            if isinstance(node,ast.ImportFrom) and node.level==1 and node.module:
                path=init.parent/(node.module.replace('.','/')+'.py')
                if path.is_file():
                    modules.add(path)
                    aliases[str(path)]=None if any(n.name=='*' for n in node.names) else {n.name for n in node.names}
    entries=[]
    for path in sorted(modules):
        if not path.resolve().is_relative_to(root.resolve()):continue
        try:tree=ast.parse(path.read_text(encoding='utf-8'))
        except (OSError,SyntaxError):continue
        package=path.relative_to(root).parts[0]; allowed=aliases.get(str(path))
        for node in tree.body:
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or node.name.startswith('_'):continue
            if allowed is not None and node.name not in allowed:continue
            doc=ast.get_docstring(node) or ''
            # Empty-doc helper functions remain indexed, with explicit missing documentation.
            entries.append({'name':node.name,'entrypoint':package+'.'+node.name,'signature':node.name+'('+ast.unparse(node.args)+')',
                'documentation':doc,'source_file':path.relative_to(root).as_posix(),'line':node.lineno,'source_sha256':sha256(path),
                'status':'native_api_not_validated','documentation_missing':not bool(doc)})
    namespace=root/'NAMESPACE'
    if namespace.is_file():
        exports=set(re.findall(r'^export\(["\']?([^"\')]+)',namespace.read_text(encoding='utf-8',errors='replace'),re.M))
        for path in sorted((root/'man').glob('*.Rd')):
            if not path.resolve().is_relative_to(root.resolve()):continue
            doc=path.read_text(encoding='utf-8',errors='replace')
            for name in re.findall(r'\\alias\{([^}]+)\}',doc):
                if name not in exports:continue
                entries.append({'name':name,'entrypoint':name,'signature':name+'(...) [see R usage below]',
                    'documentation':doc,'source_file':path.relative_to(root).as_posix(),'line':1,'source_sha256':sha256(path),'status':'native_api_not_validated','documentation_missing':False})
    return {'functions':entries[:limit],'truncated':len(entries)>limit,'discovered_count':len(entries),
            'coverage':'static Python exports and exported R documentation; dynamic exports/CLI and execution coverage are separate'}


def write_manual(folder, classification, source_report, goal='', state=None):
    folder=Path(folder); records=[]
    for source in source_report.get('sources',[]):
        if source.get('status')!='resolved' or source.get('kind')!='repository':continue
        source_dir=source.get('source_dir'); identity=source_identity({'url':source.get('original','')}) or source['source_id']
        caps=[c for c in classification.get('capabilities',[]) if source['source_id'] in c.get('source_ids',[])]
        api={'functions':[],'truncated':False,'discovered_count':0,'coverage':'mainstream usage guide; exhaustive API indexing disabled'}
        records.append({'method_id':method_id(identity),'identity':identity,'name':identity.rsplit('/',1)[-1],
            'commit':source.get('commit'),'priority_goal':goal,'capabilities':caps,'api':api,
            'usages':[u for u in classification.get('usages',[]) if source['source_id'] in u.get('source_ids',[])],
            'state':{c['capability_id']:(state or {}).get('capabilities',{}).get(c['capability_id'],{'status':'not_run'}) for c in caps}})
    report={'version':'1.0.0','methods':records,'policy':'One method workspace; functional tags do not change contracts. Native API documentation is not standard-adapter validation.'}
    write_json(folder/'method-manual.json',report)
    (folder/'METHODS.md').write_text(manual_markdown(report),encoding='utf-8')
    return report


def manual_markdown(report):
    lines=['# 方法使用手册','', '同一方法的用法集中展示。用户目标决定优先顺序；每个功能保留自己的输入、输出和验证状态。',
           '原生 API 与跨方法可替换的公共接口分开记录。此处来源文档并不证明对应依赖已装入镜像，也不等于逐项测试通过。','']
    for method in report.get('methods',[]):
        lines += ['## '+method['name'],'','源码：'+method['identity'],'固定版本：'+str(method.get('commit') or '见来源记录'),'','优先用途：'+method.get('priority_goal',''),'']
        for usage in method.get('usages',[]):
            lines += ['### '+usage['name'],'',usage['goal'],'','需要的数据：'+usage['input_summary'],'得到的结果：'+usage['output_summary'],'']
            lines += ['可选模式：'+'；'.join(usage.get('modes',[])),'']
            lines += [str(i+1)+'. '+step for i,step in enumerate(usage.get('steps',[]))]
            lines += ['']
        for cap in ([] if method.get('usages') else method.get('capabilities',[])):
            state=method.get('state',{}).get(cap['capability_id'],{})
            lines += ['### '+cap.get('name',cap['capability_id']),'','入口：`'+cap.get('entrypoint','')+'`','接口：`'+str(cap.get('contract_id'))+'`',
                      '匹配状态：'+cap['status']+'；执行状态：'+state.get('status','not_run'),cap.get('rationale',''),'']
            for key,title in [('preprocessing','输入准备与预处理'),('required_assets','必要资产'),('conflicts','兼容边界'),('evidence','来源证据')]:
                if cap.get(key):
                    import json
                    lines += [title+'：','```json',json.dumps(cap[key],ensure_ascii=False,indent=2),'```','']
            native=cap.get('native_execution')
            if native:
                lines += ['原生 API 小数据执行记录（独立于公共接口）：','```json',__import__('json').dumps(native,ensure_ascii=False,indent=2),'```','']
        lines += ['原始说明：'+method['identity']+'。预处理、评估和绘图作为上述用法的步骤；详细 API 索引仅保留在内部证据，不逐函数展开为用户功能。','']
    return '\n'.join(lines)+'\n'

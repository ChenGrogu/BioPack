"""Bounded, balanced literal source capture. Parsing never executes source code."""
import ast
from pathlib import Path
import re
from biopack.common import require,sha256


def excerpts(path,relative,goal,budget):
    text=path.read_text(encoding='utf-8',errors='replace')
    lines=text.splitlines(keepends=True)
    if len(text)<=budget:
        return [{'file':relative,'text':text,'line_start':1,'truncated':False}]
    names=set(re.findall(r'[A-Za-z_]\w*',goal));anchors=[]
    if path.suffix=='.py':
        try:
            tree=ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in names:
                    first=min([node.lineno,*[d.lineno for d in node.decorator_list]])-1
                    anchors.append((first,node.end_lineno))
        except (SyntaxError,ValueError,RecursionError):
            pass  # Non-Python/unsupported syntax remains literal evidence.
    anchors=sorted(set(anchors))
    spans=[];remaining=budget
    def take(start,end,cap):
        nonlocal remaining
        used=0;stop=start
        while stop<min(end,len(lines)) and used+len(lines[stop])<=min(cap,remaining):
            used+=len(lines[stop]);stop+=1
        if stop>start:
            spans.append({'file':relative,'text':''.join(lines[start:stop]),'line_start':start+1,'truncated':True})
            remaining-=used
    if anchors:
        take(0,anchors[0][0],min(1500,budget//5))
        for i,(start,end) in enumerate(anchors):
            take(start,end,remaining//(len(anchors)-i))
    else:
        take(0,len(lines),budget)
    return spans


def selected_evidence(source,paths,goal,total_budget=180000,per_file_cap=45000):
    root=Path(source['source_dir']).resolve()
    index={item['path']:item for item in source['files']}
    paths=list(dict.fromkeys(paths))
    require(paths and set(paths)<=set(index),'E_EVIDENCE','Selected paths must be in the pinned index')
    budget=min(per_file_cap,total_budget//len(paths));result=[]
    for relative in paths:
        path=(root/relative).resolve()
        require(path.is_relative_to(root) and path.is_file(),'E_EVIDENCE','Source path escaped its snapshot')
        require(sha256(path)==index[relative]['sha256'],'E_FROZEN','Selected source changed since capture')
        result.extend(excerpts(path,relative,goal,budget))
    return result

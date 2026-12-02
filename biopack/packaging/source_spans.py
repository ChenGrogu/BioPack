"""Bounded, balanced literal source capture. Parsing never executes source code."""
import ast
from pathlib import Path
import re
from biopack.common import require,sha256


def r_definition_spans(text, names):
    """Find literal R/S3 definitions without loading R or evaluating source.

    This is bounded source navigation, not an R parser or proof of semantics.
    Mask ordinary strings/comments so examples in them do not become anchors.
    An S3 implementation belongs to its named generic (e.g. RunPCA.Seurat).
    """
    masked=[];quote=None;escaped=False;comment=False
    for char in text:
        if comment:
            masked.append('\n' if char=='\n' else ' ')
            if char=='\n':comment=False
        elif quote:
            masked.append('\n' if char=='\n' else ' ')
            if escaped:escaped=False
            elif char=='\\':escaped=True
            elif char==quote:quote=None
        elif char=='#':comment=True;masked.append(' ')
        elif char in ('"', "'"):quote=char;masked.append(' ')
        else:masked.append(char)
    code=''.join(masked)
    definitions=list(re.finditer(r'^([A-Za-z.][\w.]*)\s*(?:<-|=)\s*function\s*\(',code,re.M))
    lines=text.splitlines(keepends=True);spans=[]
    for i,match in enumerate(definitions):
        name=match.group(1)
        if name not in names and name.split('.')[0] not in names:continue
        start=text.count('\n',0,match.start())
        end=text.count('\n',0,definitions[i+1].start()) if i+1<len(definitions) else len(lines)
        # Keep neighbouring roxygen explanations with their real line offsets.
        while start and lines[start-1].lstrip().startswith("#'"):
            start-=1
        spans.append((start,end))
    return spans


def excerpts(path,relative,goal,budget):
    if path.suffix == '.ipynb':
        from .notebooks import notebook_evidence
        return notebook_evidence(path, relative, budget)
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
    elif path.suffix.lower()=='.r':
        anchors=r_definition_spans(text,names)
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
        try: result.extend(excerpts(path,relative,goal,budget))
        except Exception as exc:
            if getattr(exc,'code',None)!='E_NOTEBOOK':raise
            source.setdefault('warnings',[]).append(f'E_NOTEBOOK: {relative}: {exc}. Raw source retained; malformed notebook not used as evidence.')
    return result

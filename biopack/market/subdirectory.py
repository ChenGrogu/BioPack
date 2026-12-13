"""Static discovery of installable source subdirectories at a fixed commit."""
from pathlib import PurePosixPath
import re


def safe_subdirectory(value):
    if not isinstance(value,str) or not value or not re.fullmatch(r'[A-Za-z0-9_./-]+',value):
        raise ValueError('Invalid source subdirectory')
    path=PurePosixPath(value)
    if path.is_absolute() or any(p in ('','..','.') for p in value.split('/')):
        raise ValueError('Invalid source subdirectory')
    return value


def metadata_paths(tree):
    if tree.get('truncated'):raise ValueError('Truncated repository tree cannot establish unique package selection')
    excluded={'test','tests','example','examples','docs','documentation','vendor','third_party','.git','data','datasets'}
    found=[]
    for entry in tree.get('tree',[]):
        path=PurePosixPath(entry.get('path',''))
        if entry.get('type')!='blob' or path.name not in ('setup.py','setup.cfg','pyproject.toml','DESCRIPTION'):continue
        if len(path.parts)<2 or len(path.parts)>5 or excluded.intersection(p.lower() for p in path.parts[:-1]):continue
        safe_subdirectory(path.parent.as_posix());found.append(path.as_posix())
    return sorted(found)


def select_candidate(candidates,method,repository):
    def normalized(s):return re.sub('[^a-z0-9]','',s.lower())
    names={normalized(method),normalized(repository.split('/')[-1])}
    matches=[c for c in candidates if normalized(c.get('name','')) in names]
    if len(matches)==1:return matches[0]
    return None

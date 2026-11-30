import hashlib
from pathlib import Path
import pytest
from biopack.common import BioPackError
from biopack.packaging.source_spans import selected_evidence
from biopack.packaging.evidence import capture,source_context


def source(tmp_path,files):
    index=[]
    for name,text in files.items():
        (tmp_path/name).write_text(text,encoding='utf-8')
        index.append({'path':name,'sha256':hashlib.sha256((tmp_path/name).read_bytes()).hexdigest()})
    return {'source_dir':str(tmp_path),'files':index,'source_id':'fixed','kind':'repository','commit':'a'*40,'status':'resolved'}


def test_late_api_and_last_file_are_not_starved(tmp_path):
    files={f'long_{i}.py':'# padding\n'*8000+'def target(x, n_genes=20):\n    return x\n' for i in range(12)}
    src=source(tmp_path,files)
    docs=selected_evidence(src,list(files),'target(x, n_genes=20)',total_budget=18000)
    assert sum(len(d['text']) for d in docs)<=18000
    for name in files:
        selected=[d for d in docs if d['file']==name]
        assert any('def target(x, n_genes=20)' in d['text'] for d in selected)
        for d in selected:
            assert ''.join(files[name].splitlines(keepends=True)[d['line_start']-1:]).startswith(d['text'])
    src['evidence']=docs
    snap=capture({'sources':[src]})
    assert any(c['line_start']==8001 for c in snap['chunks'])


def test_changed_snapshot_is_rejected(tmp_path):
    src=source(tmp_path,{'a.py':'x=1\n'});(tmp_path/'a.py').write_text('x=2\n')
    with pytest.raises(BioPackError,match='changed'):selected_evidence(src,['a.py'],'x')


def test_outside_snapshot_is_rejected(tmp_path):
    outside=tmp_path.parent/(tmp_path.name+'-outside.py');outside.write_text('x=1\n')
    src={'source_dir':str(tmp_path),'files':[{'path':'../'+outside.name,'sha256':hashlib.sha256(outside.read_bytes()).hexdigest()}]}
    with pytest.raises(BioPackError,match='escaped'):selected_evidence(src,['../'+outside.name],'x')


def test_capture_does_not_execute_repository_text(tmp_path):
    marker=tmp_path/'should-not-exist'
    code=f'from pathlib import Path\nPath({str(marker)!r}).touch()\ndef target():\n    pass\n'
    src=source(tmp_path,{'a.py':code});selected_evidence(src,['a.py'],'target')
    assert not marker.exists()


def test_context_spreads_across_files(tmp_path):
    src=source(tmp_path,{'a.py':'# target\n'*4000,'b.py':'def final_api():\n    return 1\n'})
    src['evidence']=[{'file':name,'text':(tmp_path/name).read_text()} for name in ('a.py','b.py')]
    view=source_context({'sources':[src]},'target final_api',max_chars=6000)[0]
    assert {'a.py','b.py'}=={e['file'] for e in view['evidence']}

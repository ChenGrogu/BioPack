"""Remove identical path aliases from an already verified study ZIP.

Scientific entries remain byte-identical. Only the handoff's delivery location,
its writer and this additive packaging program are updated in the new archive.
"""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,zipfile

ROOT=Path(__file__).resolve().parents[1]
BASE=Path('D:/BioPack/gpb-capability-study-20261130')

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def member(path):return path.drive.rstrip(':').upper()+'/'+path.relative_to(path.anchor).as_posix()
def main():
    source=BASE/'study-delivery-02';parent=json.loads((source/'delivery.json').read_text(encoding='utf8'))
    assert parent['status']=='passed_study_archive_integrity'
    old=source/parent['archive']['path'];assert sha(old)==parent['archive']['sha256']
    out=BASE/'study-delivery-03';out.mkdir(exist_ok=False)
    replacements={}
    for path in (ROOT/'docs/gpb-capability-final-20261130.md',ROOT/'evaluation/write_capability_handoff_20261130.py'):
        original=path.read_bytes();text=original.decode('utf8');assert 'study-delivery-02' in text
        path.write_text(text.replace('study-delivery-02','study-delivery-03'),encoding='utf8')
        replacements[member(path)]=dict(path=str(path),old_sha256=hashlib.sha256(original).hexdigest(),content=path.read_bytes())
    replacements[member(Path(__file__).resolve())]=dict(path=str(Path(__file__).resolve()),old_sha256=None,content=Path(__file__).read_bytes())
    target=out/'biopack-capability-study-evidence.zip';manifest=[];seen={};aliases=[]
    with zipfile.ZipFile(old) as src,zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as dst:
        previous=json.loads(src.read('MANIFEST.json'))
        expected={}
        for item in previous:
            if item['member'] in expected:assert expected[item['member']]['sha256']==item['sha256']
            expected[item['member']]=item
        for info in src.infolist():
            if info.filename=='MANIFEST.json':continue
            data=src.read(info);digest=hashlib.sha256(data).hexdigest()
            assert digest==expected[info.filename]['sha256']
            if info.filename in seen:
                assert seen[info.filename]==digest
                aliases.append(dict(member=info.filename,sha256=digest));continue
            seen[info.filename]=digest
            if info.filename in replacements:
                entry=replacements[info.filename];assert digest==entry['old_sha256'];data=entry['content']
            dst.writestr(info.filename,data)
            manifest.append(dict(path=expected[info.filename]['path'],member=info.filename,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)))
        assert set(seen)==set(expected)
        for name,entry in replacements.items():
            if name in seen:continue
            assert entry['old_sha256'] is None
            data=entry['content'];dst.writestr(name,data)
            manifest.append(dict(path=entry['path'],member=name,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)))
        dst.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    with zipfile.ZipFile(target) as check:
        assert len(check.namelist())==len(set(check.namelist()))
        for item in manifest:assert hashlib.sha256(check.read(item['member'])).hexdigest()==item['sha256']
    record=dict(parent)
    record.update(created_utc=datetime.now(timezone.utc).isoformat(),
        archive=dict(path=target.name,sha256=sha(target),bytes=target.stat().st_size,files=len(manifest)),
        parent_archive=dict(path=str(old),sha256=parent['archive']['sha256'],delivery_sha256=sha(source/'delivery.json')),
        identical_path_aliases_removed=aliases,
        metadata_updates=[dict(path=e['path'],old_sha256=e['old_sha256'],new_sha256=hashlib.sha256(e['content']).hexdigest()) for e in replacements.values()],
        scientific_entry_changes=0,unique_zip_members=True,script_sha256=sha(__file__))
    (out/'delivery.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'START-HERE.md').write_bytes((source/'START-HERE.md').read_bytes())
    (out/'checksums.json').write_text(json.dumps({p.name:sha(p) for p in out.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(record['status'],len(manifest),'files;',len(aliases),'identical aliases removed',flush=True)

if __name__=='__main__':main()

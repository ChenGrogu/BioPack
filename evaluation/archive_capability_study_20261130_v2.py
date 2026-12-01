"""Create an additive, checksum-indexed study supplement after terminal acceptance.

Large inputs/images remain in indexed method packages. The tested controller is
delivered by its separate exact source archive and wheel, not a mutable checkout.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,re,zipfile,stat

ROOT=Path(__file__).resolve().parents[1]
EXTENSIONS={'.py','.r','.cjs','.json','.jsonl','.yaml','.yml','.txt','.md','.log','.patch','.tsv','.csv','.bib','.svg','.pdf','.png','.tiff','.docx'}
PRIVATE={'.git','__pycache__','.venv','node_modules','auth.json','connection.json','model-settings.json','model-credentials','token','registry-before.json','empty-bundles.json','site-packages'}
SECRET=re.compile(rb'(?:sk-(?:proj-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})')


def read(p):return json.loads(Path(p).read_text(encoding='utf8'))


def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    parser=argparse.ArgumentParser()
    for name in ('acceptance','interfaces','discovery','figure2','figure3','manuscript','output'):parser.add_argument('--'+name,required=True)
    a=parser.parse_args();accept=read(a.acceptance)
    assert accept['status']=='passed_local_capability_delivery', 'Finish the declared local delivery before archiving'
    summary_path=Path(accept['methods']['summary']['path']);assert sha(summary_path)==accept['methods']['summary']['sha256']
    summary=read(summary_path)
    index_path=Path(accept['methods']['image_index']['path']);assert sha(index_path)==accept['methods']['image_index']['sha256'];index=read(index_path)
    sources=set();roots=[Path(a.acceptance).parent,summary_path.parent,index_path.parent,Path(a.interfaces),Path(a.discovery),Path(a.figure2),Path(a.figure3)]
    roots += [Path(x['path']).parent for x in summary['attempts']]
    roots += [Path(x['path']).parent for x in summary.get('additional_native_qualifications',[])]
    roots += [Path(x['bundle']).parent for x in index['methods']]
    # Earlier accepted methods are part of this study too. Preserve their
    # cited receipts and native/runtime logs, not just the most recent days.
    for method in index['methods']:
        roots += [Path(item['path']).parent for item in method.get('evidence', [])]
        bundle_path=Path(method['bundle']);bundle=read(bundle_path)
        for field in ('evidence','paper_case_evidence'):
            ref=bundle.get(field)
            if isinstance(ref,dict):
                name=ref.get('path',ref.get('external_judge'))
                if name:
                    target=(bundle_path.parent/name).resolve()
                    assert target.is_file()
                    if ref.get('sha256'):assert sha(target)==ref['sha256']
                    roots.append(target.parent)
    for case in accept['paper_cases'].values():roots.append(Path(case['bundle']).parent)
    roots += [ROOT/'artifacts/gpb-capability-execution-20261129',ROOT/'artifacts/gpb-capability-execution-20261130']
    # Preserve the rejected assembly's metadata as well as its failure receipt.
    rejected_bundle=Path('D:/BioPack/gpb-capability-study-20261130/portable-limma-voom-02')
    assert rejected_bundle.is_dir()
    roots.append(rejected_bundle)
    reuse_path=Path(accept['same_request_reuse']['path']);assert sha(reuse_path)==accept['same_request_reuse']['sha256']
    reuse=read(reuse_path);reuse_source=Path(reuse['source']['path']);assert sha(reuse_source)==reuse['source']['sha256']
    arena=read(reuse_source);roots.append(reuse_source.parent)
    for row in arena['rows']:
        roots.append(Path(row['result_path']))
        evidence=Path(row['evidence_report'])
        if not evidence.is_absolute():evidence=ROOT/evidence
        roots.append(evidence.parent)
    sources.update(Path(p) for p in reuse['checked_files'])
    roots.append(ROOT/'figures/gpb-20261129-original-editable')
    for root in roots:
        assert root.is_dir()
        # Never descend into linked directories or private state.
        import os
        for parent,dirs,names in os.walk(root,followlinks=False):
            base=Path(parent)
            dirs[:]=[n for n in dirs if n.lower() not in PRIVATE and not (base/n/'pyvenv.cfg').is_file() and not (base/n).is_symlink()
                     and not getattr(base/n,'is_junction',lambda:False)()
                     and (base/n).resolve()==(base/n).absolute()]
            sources.update(base/n for n in names if n.lower() not in PRIVATE)
    sources.add(Path(a.manuscript).resolve())
    sources.update(Path(a.manuscript).resolve().parent.glob('*'))
    sources.update((ROOT/'evaluation').glob('*20261130*.py'))
    sources.update((ROOT/'evaluation').glob('*20261130*.cjs'))
    sources.update((ROOT/'evaluation').glob('gpb_*reference*'))
    sources.update((ROOT/'evaluation').glob('gpb_*compare*'))
    sources.update((ROOT/'evaluation').glob('capability_delivery_examples.py'))
    sources.update((ROOT/'docs').glob('*capability*20261130.md'))
    sources.add(ROOT/'docs/manuscript-outline.md')
    sources.add(ROOT/'docs/capability-quickstart-20261130.md')
    sources.update(ROOT/'docs'/name for name in ('delivery-status.md','engineering-release.md','release-0.8.4rc16.md'))
    sources.update((ROOT/'figures/gpb-capability-20261130').glob('*.py'))
    sources.add(ROOT/'figures/gpb-capability-20261130/DESIGN.md')
    sources.update((ROOT/'research/manuscript-references-20261130/verified-01').glob('*'))
    # Keep the exact controller modules used by the newly completed attempts,
    # not only the later candidate archive. Large frozen inputs stay external.
    for label in ('deeptools-selection-03','wnn-selection-03','historical-paper-selection-03','recent-paper-selection-05'):
        lock=ROOT/'artifacts/gpb-capability-execution-20261130'/label/'lock.json'
        for name,expected in read(lock)['files'].items():
            path=Path(name)
            if path.suffix.lower() in EXTENSIONS and path.stat().st_size<=32*1024**2:
                assert sha(path)==expected, 'Frozen source changed: '+name
                sources.add(path)
    out=Path(a.output);out.mkdir(exist_ok=False);archive=out/'biopack-capability-study-evidence.zip'
    manifest=[];excluded=[]
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in sorted(sources):
            # Reject excluded extensions before following filesystem metadata.
            # WSL temporary BAM links can raise WinError 1920 on Windows stat.
            if any(x.lower() in PRIVATE for x in path.parts) or path.suffix.lower() not in EXTENSIONS:
                excluded.append(dict(path=str(path),reason='Not in the bounded public-evidence selection; retain original separately'));continue
            info=path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                excluded.append(dict(path=str(path),reason='Filesystem link/reparse point; not followed into public archive'));continue
            if not stat.S_ISREG(info.st_mode):continue
            if info.st_size>32*1024**2:
                excluded.append(dict(path=str(path),reason='Large artifact remains in indexed external package'));continue
            path=path.resolve()
            content=path.read_bytes()
            if SECRET.search(content):raise ValueError('Potential credential in selected artifact; archive stopped: '+str(path))
            member=path.drive.rstrip(':').upper()+'/'+path.relative_to(path.anchor).as_posix()
            z.writestr(member,content)
            manifest.append(dict(path=str(path),member=member,sha256=hashlib.sha256(content).hexdigest(),bytes=len(content)))
        z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    with zipfile.ZipFile(archive) as z:
        for item in manifest:assert hashlib.sha256(z.read(item['member'])).hexdigest()==item['sha256']
    candidate_path=Path(accept['engineering']['archive']['path']);assert sha(candidate_path)==accept['engineering']['archive']['sha256'];candidate=read(candidate_path)
    controller={}
    for key in ('source_archive','wheel'):
        item=candidate[key];path=candidate_path.parent/item['path'];assert sha(path)==item['sha256'];controller[key]=dict(path=str(path),**{k:v for k,v in item.items() if k!='path'})
    record=dict(status='passed_study_archive_integrity',created_utc=datetime.now(timezone.utc).isoformat(),acceptance=dict(path=str(Path(a.acceptance).resolve()),sha256=sha(a.acceptance)),
        archive=dict(path=archive.name,sha256=sha(archive),bytes=archive.stat().st_size,files=len(manifest)),controller=controller,
        method_image_index=dict(path=str(index_path),sha256=sha(index_path)),excluded_files=excluded,
        scope='Study source, logs, failed attempts, receipts, figure data and manuscript. Images/large inputs remain in method packages; exact tested controller source/wheel delivered separately.',
        privacy='Explicit path exclusions plus high-confidence token-pattern scan; not a guarantee against every possible secret format. Scientific model prompts retained; operator registries omitted.',script_sha256=sha(__file__))
    (out/'delivery.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'START-HERE.md').write_text('# BioPack study handoff\n\nUse the separately verified controller source/wheel listed in delivery.json to install the Agent. The evidence ZIP supplements that frozen release; it does not replace the tested controller with the current checkout.\n\nMethod containers and complete real inputs remain in the method directories listed by the verified image index. Copy an entire method directory to Linux, then follow its WORKFLOW.md and run.py examples. Docker and SingularityCE results, original comparisons and standalone launcher status remain separate.\n\nThe evidence ZIP retains source paths as E/... and D/... for traceability. Large scientific inputs and images, private connection state, credentials, virtual environments and operator registries are excluded. Scientific prompts and model responses are retained after the stated credential-pattern check. Failed and superseded attempts remain failed. The 14-method capability proportion is not an autonomous success rate; neither paper case claims whole-paper reproduction.\n',encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({p.name:sha(p) for p in out.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(record['status'],len(manifest),'files')


if __name__=='__main__':main()

"""New source snapshots after the native R build-metadata capture repair."""
from pathlib import Path
import sys
import yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.sources import resolve_sources


def main():
    study=Path('D:/BioPack/formal-study-20261125');out=study/'source-build-refresh-03';out.mkdir(exist_ok=False);rows=[]
    previous=[study/'experiment-calibration-selection-01/sources/sources.json',study/'heldout-source-review-01/limma/resolved/sources.json',study/'heldout-source-review-01/scpred/resolved/sources.json',study/'heldout-source-review-01/pycistopic/resolved/sources.json']
    for old in previous:
        original=read_json(old)['sources'][0];sid=original['source_id'];dest=out/sid;dest.mkdir()
        source=dict(id=sid,kind='repository',url=original['original'],revision=original['commit'],transport='archive')
        manifest=dest/'sources.yaml';manifest.write_text(yaml.safe_dump(dict(sources=[source]),sort_keys=False),encoding='utf8')
        row=dict(source_id=sid,old_report=str(old),old_sha256=sha256(old),commit=original['commit'],status='not_run')
        try:
            report,_=resolve_sources(manifest,dest/'resolved');fresh=report['sources'][0];require(fresh['status']=='resolved','E_SOURCE','Resolution failed')
            before={f['path']:f['sha256'] for f in original['files']};after={f['path']:f['sha256'] for f in fresh['files']}
            require(fresh['commit']==original['commit'],'E_VERSION','Do not move original source version')
            require(all(after.get(k)==v for k,v in before.items()),'E_SOURCE','Existing original source bytes differ')
            row.update(status='passed',source_report=str(dest/'resolved/sources.json'),source_report_sha256=sha256(dest/'resolved/sources.json'),added_files=sorted(set(after)-set(before)),existing_original_files_unchanged=True)
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_SOURCE'),error=str(exc))
        rows.append(row);write_json(out/'report.json',dict(status='running',runs=rows));print(sid,row['status'],row.get('added_files'),flush=True)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,scope='Controller source extraction compatibility fix, new development/source attempts. No original algorithm modification. Previous calibration sources and failures preserved.'))


if __name__=='__main__':main()

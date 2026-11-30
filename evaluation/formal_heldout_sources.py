"""Capture candidate official sources for feasibility review, not adapter generation."""
from pathlib import Path
import sys
import time
import urllib.request
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import write_json,sha256
from biopack.packaging.sources import resolve_sources
import yaml

STUDY=Path('D:/BioPack/formal-study-20261125')
CANDIDATES=[('scpred','https://github.com/powellgenomicslab/scPred','master'),
 ('limma','https://github.com/bioc/limma','RELEASE_3_20'),
 ('pycistopic','https://github.com/aertslab/pycisTopic','main'),
 ('macs3','https://github.com/macs3-project/MACS','v3.0.3')]


def main():
    dest=STUDY/'heldout-source-review-01';dest.mkdir(exist_ok=False);rows=[]
    for name,url,revision in CANDIDATES:
        folder=dest/name;folder.mkdir();manifest=folder/'sources.yaml'
        manifest.write_text(yaml.safe_dump(dict(sources=[dict(id=name,kind='repository',url=url,revision=revision,transport='archive')]),sort_keys=False),encoding='utf8')
        start=time.monotonic();row=dict(method=name,url=url,requested_revision=revision,status='not_run',adapter_authored=False,model_calls=0)
        try:
            result,_=resolve_sources(manifest,folder/'resolved');r=result['sources'][0]
            row.update(status=r['status'],commit=r.get('commit'),snapshot_sha256=r.get('snapshot_sha256'),source_report=str(folder/'resolved/sources.json'),warnings=r.get('warnings',[]),errors=r.get('error'))
        except Exception as exc:row.update(status='failed',error=str(exc))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
        write_json(dest/'report.json',dict(status='review_in_progress',candidates=rows,selection_frozen=False,heldout_model_trials_started=False));print(name,row['status'],flush=True)
    write_json(dest/'report.json',dict(status='sources_captured' if all(x['status']=='resolved' for x in rows) else 'incomplete',candidates=rows,selection_frozen=False,heldout_model_trials_started=False))


if __name__=='__main__':main()

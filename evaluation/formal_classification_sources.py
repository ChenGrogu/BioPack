"""Capture official classification material without executing third-party code.

This is source curation, not an independently labelled benchmark or a build.
Each repository keeps its own resolution record and failures are retained.
"""
from pathlib import Path
import sys
import time
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, sha256
from biopack.packaging.sources import resolve_sources

STUDY = Path('D:/BioPack/formal-study-20261125')
SOURCES = [
    ('singler', 'https://github.com/bioc/SingleR', 'RELEASE_3_20'),
    ('signac', 'https://github.com/stuart-lab/signac', '1.14.0'),
    ('tangram', 'https://github.com/broadinstitute/Tangram', '4c68995a418f41dc8caef567598c4d9b47781a13'),
    ('multivi', 'https://github.com/scverse/scvi-tools', '1.4.2'),
    ('celltypist', 'https://github.com/Teichlab/celltypist', '1.7.1'),
    ('scgpt', 'https://github.com/bowang-lab/scGPT', 'v0.2.4'),
    ('scenicplus', 'https://github.com/aertslab/scenicplus', 'v1.0a2'),
    ('alphafold', 'https://github.com/google-deepmind/alphafold', 'v2.3.2'),
    ('spades', 'https://github.com/ablab/spades', 'main'),
]


def main():
    out = STUDY/'classification-source-review-01'
    out.mkdir(exist_ok=False)
    record = dict(status='running', driver_sha256=sha256(__file__), sources=[],
                  formal_heldout_packaging=False, independent_label_review='pending',
                  classification_model_calls=0, source_code_executed=False,
                  purpose='Curate 6 compatible-workflow cases, 2 under-specified-mode cases, 2 resource-unavailable scenarios and 2 out-of-scope sources. Multiple scientific/implementation reasons may coexist; do not force a single status as gold.')
    write_json(out/'source-selection.json', dict(sources=SOURCES, chosen_before_classification=True,
               references=['https://github.com/Teichlab/celltypist', 'https://github.com/bowang-lab/scGPT',
                           'https://github.com/aertslab/scenicplus', 'https://github.com/google-deepmind/alphafold',
                           'https://github.com/ablab/spades']))
    for name, url, revision in SOURCES:
        folder=out/name;folder.mkdir();manifest=folder/'sources.yaml'
        manifest.write_text(yaml.safe_dump(dict(sources=[dict(id=name,kind='repository',url=url,
                                     revision=revision,transport='archive')]),sort_keys=False),encoding='utf8')
        row=dict(source_id=name,url=url,requested_revision=revision,status='not_run')
        tick=time.monotonic()
        try:
            report,_=resolve_sources(manifest,folder/'resolved')
            source=report['sources'][0]
            row.update(status=source['status'],commit=source.get('commit'),
                       report=str(folder/'resolved/sources.json'),report_sha256=sha256(folder/'resolved/sources.json'),
                       snapshot_sha256=source.get('snapshot_sha256'),error=source.get('error'))
        except Exception as exc:
            row.update(status='failed',code=getattr(exc,'code','E_SOURCE'),error=str(exc))
        row['elapsed_seconds']=time.monotonic()-tick;record['sources'].append(row)
        write_json(out/'report.json',record);print(name,row['status'],flush=True)
    for name,path in [('edger',STUDY/'source-build-refresh-03/edger/resolved/sources.json'),
                      ('macs3',STUDY/'heldout-source-review-02/resolved/sources.json')]:
        source=read_json(path)['sources'][0]
        record['sources'].append(dict(source_id=name,status=source['status'],report=str(path),
            report_sha256=sha256(path),commit=source.get('commit'),snapshot_sha256=source.get('snapshot_sha256'),
            reused_existing_source_bytes=True,classification_model_calls=0))
    record['status']='captured' if all(x['status']=='resolved' for x in record['sources']) else 'incomplete'
    write_json(out/'report.json',record)


if __name__=='__main__':main()

"""Supplementary input inventory from frozen requests and actual HDF5 axes.

This is metadata inspection, not a substitute for full input validators or
download checksums. Related views/requests retain their input-hash linkage.
"""
import csv
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import h5py
from biopack.common import ROOT,read_json,write_json,sha256,require

STUDY=Path('D:/BioPack/formal-study-20261125')
SELECTIONS=['annotation-selection-02','bulk-selection-01','atac-binary-selection-01',
            'multiome-selection-02','spatial-selection-02','arena-added-selection-01']


def main():
    out=ROOT/'artifacts/formal-recovery-20261126/publication-data-manifest-01';out.mkdir(exist_ok=False)
    rows=[];sources=[]
    for name in SELECTIONS:
        path=STUDY/name/'lock.json';require(path.is_file(),'E_INPUT_MISSING','Missing selected data lock '+str(path))
        doc=read_json(path);sources.append(dict(path=str(path),sha256=sha256(path)))
        for ds in doc['datasets']:
            p=Path(ds['request']);require(sha256(p)==ds['request_sha256'],'E_FROZEN','Request changed')
            req=read_json(p)
            for role,desc in req['inputs'].items():
                data=(p.parent/desc['path']).resolve()
                row=dict(selection=name,dataset=ds['id'],cohort=ds['cohort'],interface=req['contract_id'],role=role,
                         format=desc['format'],semantic_type=desc['semantic_type'],modality=desc.get('modality'),
                         scale=desc.get('scale'),unit=desc.get('unit'),observation_unit=desc.get('observation_unit'),
                         species=desc.get('species'),assembly=desc.get('assembly'),feature_namespace=desc.get('feature_namespace'),
                         source_counting_unit=desc.get('source_counting_unit'),evidence_kind=desc.get('evidence_kind',desc.get('source_kind')),
                         input_sha256=desc['sha256'],request_sha256=sha256(p),request=str(p),path=str(data),bytes=data.stat().st_size,
                         n_observations=None,n_features=None,axis_validation='not_applicable',scientific_fit=False)
                if desc['format']=='h5ad':
                    with h5py.File(data,'r') as f:
                        for axis,target in [('obs','n_observations'),('var','n_features')]:
                            key=f[axis].attrs['_index'];key=key.decode() if isinstance(key,bytes) else key
                            row[target]=len(f[axis][key])
                        row['axis_validation']='actual_HDF5_identity_array_lengths; full_content_checks_recorded_by_original_selection'
                rows.append(row)
    fields=list(rows[0]);fields=list(dict.fromkeys([*fields,*(key for row in rows for key in row)]))
    with (out/'datasets.tsv').open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t');writer.writeheader();writer.writerows(rows)
    write_json(out/'manifest.json',dict(status='passed_metadata_inventory',sources=sources,rows=rows,driver_sha256=sha256(__file__),
        distinct_input_hashes=len({r['input_sha256'] for r in rows}),distinct_requests=len({r['request_sha256'] for r in rows}),
        data_independence='Hash/shape counts are not counts of independent studies or biological subjects',
        checksums='Request bytes reverified; input hashes quoted from frozen requests, not recomputed by this metadata-only inventory',
        scope='Initial and added complete-data arenas/multiome/spatial; bulk ATAC chain and application-paper roles have separate manifests',
        scientific_fit_count=0))
    print(out)


if __name__=='__main__':main()

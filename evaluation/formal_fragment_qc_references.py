"""Full-fragment native QC feasibility on two existing complete captures.

This creates direct-original evidence, not an automatic adapter or another
independent biological cohort. No TSS enrichment or FRiP is synthesized.
"""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import h5py
import pandas as pd
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation import native_container

STUDY=Path('D:/BioPack/formal-study-20261125')
IMAGE='sha256:4435a848bd2ff0f2f14307c5e5760437fdc37958baede5eaf70f3d67d5c6eeb8'


def main():
    out=STUDY/'fragment-qc-original-references-01';out.mkdir(exist_ok=False)
    gates=[STUDY/'fragments-downloads-01/downloads.json',STUDY/'macs3-heldout-original-references-02/report.json',STUDY/'arena-added-references-01/report.json']
    record=dict(status='waiting_for_full_downloads_and_active_io',driver_sha256=sha256(__file__),image_id=IMAGE,
        source_package='Signac1.14.0',source_commit='0b33b1154f9a610897d1efad2c0065081c4e7132',
        gates=list(map(str,gates)),runs=[],scientific_scope='Complete fragment-length QC counts only; TSS enrichment and FRiP not computed',
        interface_registration='not_run',automatic_generation='not_run',formal_heldout=False,new_independent_datasets=0,
        counting_semantics=dict(fragment='one collapsed fragment record',readpair_support='sum of producer readSupport, not unique molecules',
                                short_length='L <147',mononucleosomal_length='147 <L <294',length_147_or_294='included in total but neither class',
                                genomic_scope='All contigs in the published fragment file; no new chromosome/MAPQ/filter/Tn5 changes',
                                barcode_scope='Every source-called object in the already fixed full-capture matrix; explicit source_barcode mapping'))
    code=out/'code';code.mkdir();shutil.copyfile(ROOT/'evaluation/signac_fragment_qc_original.R',code/'original.R')
    record['native_script_sha256']=sha256(code/'original.R');write_json(out/'report.json',record);wait=time.monotonic()
    try:
        while not all(p.exists() and read_json(p).get('status') not in ('running','waiting') for p in gates):
            require(time.monotonic()-wait<21600,'E_UPSTREAM_TIMEOUT','Six-hour bounded full-fragment prerequisite wait exceeded')
            time.sleep(10)
        downloads=read_json(gates[0]);require(downloads['status']=='passed','E_DOWNLOAD','At least one complete fragments/index download failed')
        record.update(status='running',download_report_sha256=sha256(gates[0]));write_json(out/'report.json',record)
        paths=[('atac_10246',STUDY/'added-arena-inputs-02/atac_pbmc_10246/atac_binary.h5ad'),
               ('multiome_10970',STUDY/'multiome-data-02/10k_PBMC_Multiome_nextgem_Chromium_X/atac_binary.h5ad')]
        with process.runtime_session():
            for name,matrix in paths:
                dest=out/name;dest.mkdir();row=dict(dataset=name,status='not_run',output=str(dest));record['runs'].append(row);start=time.monotonic()
                try:
                    with h5py.File(matrix,'r') as h:
                        obs=h['obs'];decode=lambda a:[x.decode() if isinstance(x,bytes) else str(x) for x in a]
                        table=pd.DataFrame(dict(object_id=decode(obs['_index'][:]),source_barcode=decode(obs['source_barcode'][:])))
                    require(table.nunique().eq(len(table)).all(),'E_ID','Object/barcode mapping must be one-to-one within the capture')
                    table.to_csv(dest/'cells.tsv',sep='\t',index=False)
                    frag=next(r for r in downloads['files'] if r['name']==name+'.fragments.tsv.gz')
                    require(Path(frag['path']).stat().st_size==frag['size_bytes'],'E_CHECKSUM','Downloaded fragment length changed')
                    row.update(objects=len(table),source_matrix=str(matrix),cells_sha256=sha256(dest/'cells.tsv'),fragment=frag,
                               source_hash_verification='SHA256 computed during complete immutable download; read-only mounted original, full file consumed by native API')
                    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                         '--cpus','1','--memory','2048m','--tmpfs','/tmp:rw,size=128m','-e','HOME=/tmp','-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1']
                    for src,target,ro in [(code,'/reference',True),(Path(frag['path']),'/fragments.tsv.gz',True),(dest,'/outputs',False)]:
                        cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                    cmd+=['--entrypoint','Rscript',IMAGE,'--vanilla','/reference/original.R','/fragments.tsv.gz','/outputs/cells.tsv','/outputs/native_counts.tsv']
                    with (dest/'runtime.log').open('w',encoding='utf8') as log:p=native_container.run(cmd,log,7200,row)
                    require(p.returncode==0,'E_REFERENCE','Original CountFragments failed; preserve its log')
                    result=pd.read_csv(dest/'native_counts.tsv',sep='\t')
                    require(result.object_id.tolist()==table.object_id.tolist(),'E_ID','Native output lost/reordered object identity')
                    row.update(status='passed',reference_sha256=sha256(dest/'native_counts.tsv'),
                               sum_unique_fragments_in_called_cells=int(result.n_fragments.sum()),sum_readpair_support=int(result.readpair_support.sum()),
                               ratio_missing=int(result.nucleosome_ratio.isna().sum()))
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(name,row['status'],flush=True)
        record['status']='passed' if len(record['runs'])==2 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
    write_json(out/'report.json',record)


if __name__=='__main__':main()

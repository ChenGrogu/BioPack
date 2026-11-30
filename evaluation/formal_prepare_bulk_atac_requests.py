"""Full-source BAM requests; retain all declared reference contigs and MAPQ 0.

Producer filtering/Tn5 provenance is separate from bounded file checks and the
independently recorded full samtools flagstat audit. No alignment subsampling.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.atac_bam import inspect_bam
from biopack.validation import validate_inputs


def main():
    root=Path('D:/BioPack/formal-study-20261125');out=root/'bulk-atac-requests-01';out.mkdir(exist_ok=False)
    ref=root/'bulk-atac-reference-01/hg38.chrom.sizes';rows=[]
    for name in ('ENCFF128WZG','ENCFF534DCE','ENCFF415FEC','ENCFF646NWY'):
        download=read_json(root/'bulk-atac-downloads-02'/(name+'.bam.receipt.json'));require(download['status']=='passed','E_SOURCE','Download incomplete')
        bam=Path(download['path']);probe=inspect_bam(bam);line=download['cell_line'];rep=download['biological_replicates'];require(len(rep)==1,'E_DESIGN','Require one biological culture replicate')
        d=dict(path=str(bam),sha256=download['sha256'],format='bam',semantic_type='bulk_atac_paired_alignment',modality='atac',starting_material='alignment',
            assembly='GRCh38',species='Homo sapiens',sample_id=f'{line}_biorep_{rep[0]}',biological_replicate_id=download['experiment']+':'+str(rep[0]),
            coordinate_convention='0-based-half-open',sort_order='coordinate',read_layout='paired',signal_unit='paired_fragment',duplicates='removed_by_declared_producer',tn5_shift='not_applied',
            minimum_mapping_quality=0,included_chromosomes=list(probe['references']),
            filtering_source='ENCODE alignment/filtering step v2.1, portal alignments product; upstream MarkDuplicates history. Declaration supported by full flagstat audit separately, not independent duplicate reconstruction. Observed low MAPQ retained; no implicit MAPQ30 or second duplicate filtering.',
            source='https://www.encodeproject.org/files/'+name+'/',source_version=name+':'+download['sha256'])
        r=dict(path=str(ref),sha256=sha256(ref),format='tsv',semantic_type='reference_chromosome_sizes',assembly='GRCh38',species='Homo sapiens',source='https://hgdownload.soe.ucsc.edu/goldenPath/hg38/bigZips/hg38.chrom.sizes',version='hg38:sha256:'+sha256(ref))
        req=dict(protocol_version='1.0.0',contract_id='peak_calling/bulk_paired_alignment@2.0.0',inputs=dict(alignment=d,genome_sizes=r),parameters=dict(qvalue=0.01,effective_genome_size=2913022398),execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=3600,network=False))
        p=out/(name+'.json');write_json(p,req)
        row=dict(file_id=name,request=str(p),request_sha256=sha256(p),whole_source_bytes=download['size_bytes'],reference_contigs=len(probe['references']),status='not_run')
        try:
            _,loaded=validate_inputs(req,out);del loaded;row['status']='passed'
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_VALIDATION'),error=str(exc))
        rows.append(row);write_json(out/'report.json',dict(status='running',runs=rows));print(name,row['status'],flush=True)
    write_json(out/'report.json',dict(status='passed' if all(x['status']=='passed' for x in rows) else 'incomplete',runs=rows,
        scope='Full published source BAMs, including all source contigs. Later common primary-nuclear region construction is a separate declared task. Culture replicates are not independent human donors.',
        upstream_processing='not_reproduced',native_full_file_audit='bulk-atac-inspection-02/report.json',producer_source_evidence='encode-pipeline-review-01/receipt.json',method_analysis='not_run'))


if __name__=='__main__':main()

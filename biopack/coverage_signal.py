"""Streaming checks for unnormalized aligned-read coverage on complete chromosomes."""
import csv
import math
from pathlib import Path
from biopack.common import require, resolve, sha256
from biopack.atac_bam import validate_input as validate_bam

COLUMNS=['sample_id','chrom','start','end','value','unit','assembly']
UNIT='aligned_read_overlap_per_bin'


def validate_input(request,base):
    loaded=validate_bam(request,base)
    d=request['inputs']['alignment']
    require(d['signal_unit']=='aligned_read' and d['tn5_shift']=='not_applied','E_SEMANTICS','Read-alignment coverage requires unshifted aligned reads')
    require(len(set(d['included_chromosomes']))==len(d['included_chromosomes']),'E_ASSEMBLY','Repeated chromosome')
    # Existing BAM validator checks the complete file digest, dictionary and bounded
    # records. Full producer flag audit remains separately recorded evidence.
    return loaded


def checked_rows(path,request,loaded):
    d=request['inputs']['alignment'];sizes=loaded['genome_sizes']['sizes']
    chromosomes=sorted(d['included_chromosomes']);bins=request['parameters']['bin_size']
    chrom_index=0;previous_end=0;count=0
    with Path(path).open(encoding='utf8',newline='') as stream:
        reader=csv.DictReader(stream,delimiter='\t')
        require(reader.fieldnames==COLUMNS,'E_OUTPUT','Coverage fields/order differ')
        for row in reader:
            require(None not in row and all(v is not None for v in row.values()),'E_OUTPUT','Malformed coverage row')
            require(row['sample_id']==d['sample_id'] and row['assembly']==d['assembly'] and row['unit']==UNIT,'E_OUTPUT','Coverage sample/assembly/unit differs')
            chrom=row['chrom']
            require(chrom_index<len(chromosomes),'E_OUTPUT','Unexpected additional chromosome')
            if chrom!=chromosomes[chrom_index]:
                require(previous_end==sizes[chromosomes[chrom_index]],'E_OUTPUT','Missing terminal coverage')
                chrom_index+=1;previous_end=0
                require(chrom_index<len(chromosomes) and chrom==chromosomes[chrom_index],'E_OUTPUT','Chromosome order, identity or coverage missing')
            try:
                start=int(row['start']);end=int(row['end']);value=float(row['value'])
            except (ValueError,TypeError):
                require(False,'E_OUTPUT','Invalid numeric coverage')
            require(str(start)==row['start'] and str(end)==row['end'],'E_OUTPUT','Coordinates must be canonical integers')
            require(start==previous_end and 0<=start<end<=sizes[chrom],'E_OUTPUT','Gap, overlap or out-of-reference coverage')
            require(start%bins==0 and (end%bins==0 or end==sizes[chrom]),'E_OUTPUT','Coverage boundaries differ from requested bins')
            require(math.isfinite(value) and value>=0 and value.is_integer(),'E_OUTPUT','Raw read-overlap values must be finite nonnegative integers')
            previous_end=end;count+=1
            yield row
    require(count>0 and chrom_index==len(chromosomes)-1 and previous_end==sizes[chromosomes[-1]],'E_OUTPUT','Incomplete chromosome coverage')


def validate_output(request,loaded,output,base):
    path=resolve(base,output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(),'E_OUTPUT','Coverage path missing or outside result folder')
    require(sha256(path)==output['sha256'],'E_OUTPUT','Coverage checksum differs')
    for _ in checked_rows(path,request,loaded):pass
    return True

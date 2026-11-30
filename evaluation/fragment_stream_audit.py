"""Bounded-memory full-file fragment checks, executed inside a container.

This is an independent content audit, not a replacement for Signac analysis.
Producer reference and Tn5 assertions remain provenance declarations, not a
sequence-level proof. All records, including background barcodes, are checked.
"""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

BGZF_EOF = bytes.fromhex('1f8b08040000000000ff0600424302001b0003000000000000000000')


def need(ok, message):
    if not ok: raise ValueError(message)


def rows_audit(lines, barcodes):
    need(len(barcodes) == len(set(barcodes)), 'Duplicate declared cell barcode')
    counts = {b: [0, 0, 0, 0] for b in barcodes}
    headers = []; chromosomes = []; completed = set(); current = None; previous_start = -1
    tied_records = set(); total = 0; support = 0; max_tie_group = 0
    for raw in lines:
        if raw.startswith('#'):
            need(total == 0, 'Header appears after data'); headers.append(raw.rstrip()); continue
        fields = raw.rstrip('\r\n').split('\t')
        need(len(fields) == 5, 'Expected exactly five historical producer columns')
        chrom, start_text, end_text, barcode, multiplicity_text = fields
        need(chrom and barcode and all(x.isascii() and x.isdigit() for x in (start_text,end_text,multiplicity_text)), 'Invalid identity or integer representation')
        start, end, multiplicity = int(start_text), int(end_text), int(multiplicity_text)
        need(end > start and multiplicity >= 1, 'Invalid half-open interval or read-pair support')
        if chrom != current:
            need(chrom not in completed, 'Chromosome blocks are interleaved')
            if current is not None: completed.add(current)
            current = chrom; chromosomes.append(chrom); previous_start = -1; tied_records.clear()
        need(start >= previous_start, 'Coordinates decrease within chromosome')
        if start != previous_start: tied_records.clear()
        key = (end, barcode)
        need(key not in tied_records, 'Duplicate collapsed fragment record')
        tied_records.add(key); max_tie_group = max(max_tie_group, len(tied_records)); previous_start = start
        total += 1; support += multiplicity
        if barcode in counts:
            item = counts[barcode]; length = end - start
            item[0] += 1; item[1] += multiplicity; item[2] += int(length < 147); item[3] += int(147 < length < 294)
        if total % 10000000 == 0: print('Audited', total, 'records', flush=True)
    need(total > 0, 'Empty fragment data')
    need(all(x[0] > 0 for x in counts.values()), 'A declared source-called cell is absent from the complete file')
    return dict(total_records=total, total_readpair_support=support, chromosomes=chromosomes,
                max_same_start_records=max_tie_group, header=headers), counts


class HashReader:
    def __init__(self, stream): self.stream=stream; self.digest=hashlib.sha256(); self.bytes_read=0
    def read(self, size=-1):
        block=self.stream.read(size); self.digest.update(block); self.bytes_read+=len(block); return block


def audit(fragments, index, cells, native, output, expected_sha256):
    fragments, index, output = Path(fragments), Path(index), Path(output)
    output.mkdir(exist_ok=True)
    with Path(cells).open() as h: cell_rows=list(csv.DictReader(h,delimiter='\t'))
    barcodes=[r['source_barcode'] for r in cell_rows]
    need(len({r['object_id'] for r in cell_rows})==len(cell_rows), 'Duplicate object ID')
    with fragments.open('rb') as h:
        h.seek(-len(BGZF_EOF),2); need(h.read()==BGZF_EOF,'Missing BGZF EOF marker')
    with fragments.open('rb') as h:
        reader=HashReader(h)
        with gzip.GzipFile(fileobj=reader) as z:
            result, counts=rows_audit((line.decode('ascii') for line in z),barcodes)
        need(reader.bytes_read==fragments.stat().st_size, 'Full compressed file was not consumed')
        need(reader.digest.hexdigest()==expected_sha256, 'Complete compressed checksum differs from download receipt')
    with gzip.open(index,'rb') as h:
        need(h.read(4)==b'TBI\x01','Expected native tabix index')
        nref,fmt,colseq,colbeg,colend,meta,skip,names_size=struct.unpack('<8i',h.read(32))
        need(0<names_size<10000000,'Invalid tabix reference-name length')
        names=h.read(names_size).rstrip(b'\0').decode('ascii').split('\0')
    need(nref==len(names) and names==result['chromosomes'],'Tabix reference order differs from full stream')
    need((colseq,colbeg,colend,meta,skip)==(1,2,3,ord('#'),0),'Unexpected tabix column convention')
    with Path(native).open() as h: original=list(csv.DictReader(h,delimiter='\t'))
    need([x['object_id'] for x in original]==[x['object_id'] for x in cell_rows],'Native identity/order mismatch')
    for cell, row in zip(cell_rows,original):
        need(row['source_barcode']==cell['source_barcode'],'Native barcode mismatch')
        observed=[int(row[k]) for k in ['n_fragments','readpair_support','short_fragments','mononucleosomal_fragments']]
        need(observed==counts[cell['source_barcode']],'Independent full-stream counts disagree with native Signac')
    result.update(status='passed',cells=len(cell_rows),fragment_sha256=reader.digest.hexdigest(),
        compressed_bytes=reader.bytes_read,index_header=dict(format=fmt,columns=[colseq,colbeg,colend],references=nref),
        index_verification='Checksum-bound index header/reference order only; not exhaustive random-access verification',
        native_comparison='All cell IDs and four integer count fields exactly agree',
        source_reference_semantics='Producer header recorded; no independent sequence or biological identity proof',
        scientific_scope='Content audit and original fragment-length QC; TSS enrichment/FRiP not computed')
    (output/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','cells','total_records','total_readpair_support']}),flush=True)


if __name__=='__main__':audit(*sys.argv[1:])

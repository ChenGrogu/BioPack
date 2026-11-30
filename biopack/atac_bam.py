"""Portable BAM structure/identity checks; producer filtering remains a declaration.

Full checksum, BGZF EOF, reference dictionary and bounded alignment probes are
checked. This does not pretend to re-audit every read's filtering or its biology.
"""
import gzip
from pathlib import Path
import struct
import numpy as np
import pandas as pd
from biopack.common import require,resolve,sha256
from biopack.validation import ids

EOF=bytes.fromhex('1f8b08040000000000ff0600424302001b0003000000000000000000')


def inspect_bam(path,max_records=1000):
    path=Path(path)
    with path.open('rb') as f:
        head=f.read(12);require(len(head)==12 and head[:3]==b'\x1f\x8b\x08' and head[3]&4,'E_ALIGNMENT','BAM requires BGZF, not ordinary gzip')
        extra=f.read(struct.unpack('<H',head[10:12])[0]);offset=0;block_size=None
        while offset+4<=len(extra):
            tag=extra[offset:offset+2];length=struct.unpack('<H',extra[offset+2:offset+4])[0];offset+=4
            require(offset+length<=len(extra),'E_ALIGNMENT','Truncated BGZF extra field')
            if tag==b'BC':
                require(length==2 and block_size is None,'E_ALIGNMENT','Invalid BGZF BC field');block_size=struct.unpack('<H',extra[offset:offset+2])[0]+1
            offset+=length
        require(offset==len(extra) and block_size is not None and 26<=block_size<=65536,'E_ALIGNMENT','Missing/invalid BGZF block size')
        f.seek(-len(EOF),2);require(f.read()==EOF,'E_ALIGNMENT','Missing standard BAM/BGZF end marker')
    def exact(f,n):
        b=f.read(n);require(len(b)==n,'E_ALIGNMENT','Truncated BAM structure');return b
    def integer(f):return struct.unpack('<i',exact(f,4))[0]
    with gzip.open(path,'rb') as f:
        require(exact(f,4)==b'BAM\x01','E_ALIGNMENT','Not BAM data')
        n=integer(f);require(0<=n<=50_000_000,'E_ALIGNMENT','Invalid BAM header length');header=exact(f,n).decode('utf8')
        nref=integer(f);require(0<nref<=1_000_000,'E_ALIGNMENT','Invalid reference dictionary');refs={};order=[]
        for _ in range(nref):
            length=integer(f);require(1<length<=10000,'E_ALIGNMENT','Invalid reference name');name=exact(f,length);require(name[-1:]==b'\0','E_ALIGNMENT','Unterminated reference name')
            chrom=name[:-1].decode('utf8');size=integer(f);require(chrom not in refs and size>0,'E_ALIGNMENT','Duplicate/empty reference');refs[chrom]=size;order.append(chrom)
        probes=[]
        for _ in range(max_records):
            raw=f.read(4)
            if not raw:break
            require(len(raw)==4,'E_ALIGNMENT','Truncated record size');length=struct.unpack('<i',raw)[0];require(32<=length<=10_000_000,'E_ALIGNMENT','Invalid alignment block size')
            b=exact(f,length);rid,pos,bin_mq_nl,flag_nc,seq_len,mate_id,mate_pos,tlen=struct.unpack('<iiIIiiii',b[:32]);flag=flag_nc>>16
            require(-1<=rid<nref and -1<=mate_id<nref and seq_len>=0,'E_ALIGNMENT','Invalid reference/sequence identity')
            if rid>=0:require(0<=pos<refs[order[rid]],'E_COORDINATES','Alignment outside reference')
            probes.append(dict(flag=flag,mapq=(bin_mq_nl>>8)&255,chrom=order[rid] if rid>=0 else None))
    require(probes,'E_ALIGNMENT','Empty alignment file')
    return dict(header=header,references=refs,probes=probes,validation_scope='BGZF header, EOF and BAM dictionary; bounded first-alignment probe, not a full filtering audit or checksum calculation')


def validate_input(request,base):
    loaded={}
    for role,d in request['inputs'].items():
        p=resolve(base,d['path']);require(p.is_file(),'E_INPUT_MISSING',role);require(sha256(p)==d['sha256'],'E_CHECKSUM',role);loaded[role]={'path':p}
    desc=request['inputs']['alignment'];ref=request['inputs']['genome_sizes']
    require(desc['assembly']==ref['assembly'] and desc['species']==ref['species'],'E_ASSEMBLY','Reference assembly/species differs')
    table=pd.read_csv(loaded['genome_sizes']['path'],sep='\t',header=None,names=['chrom','length'],dtype={'chrom':str})
    ids(table.chrom,'Reference chromosomes');require(table.length.notna().all() and (table.length>0).all() and (table.length%1==0).all(),'E_ASSEMBLY','Invalid chromosome lengths')
    sizes=dict(zip(table.chrom,table.length.astype(int)));info=inspect_bam(loaded['alignment']['path'])
    hd=[dict(v.split(':',1) for v in line.split('\t')[1:]) for line in info['header'].splitlines() if line.startswith('@HD\t')]
    require(len(hd)==1 and hd[0].get('SO')=='coordinate','E_ALIGNMENT','Coordinate-sorted BAM required')
    require(set(desc['included_chromosomes'])<=set(info['references']) and set(desc['included_chromosomes'])<=set(sizes),'E_ASSEMBLY','Declared chromosomes absent')
    require(all(info['references'][c]==sizes[c] for c in desc['included_chromosomes']),'E_ASSEMBLY','Reference lengths conflict')
    for r in info['probes']:
        require((r['flag']&3)==3 and not(r['flag']&3844),'E_ALIGNMENT','Probe violates proper paired primary, mapped, quality-pass, duplicate-removed declaration')
        require(r['mapq']>=desc['minimum_mapping_quality'],'E_ALIGNMENT','Probe mapping quality contradicts declaration')
        require(r['chrom'] in desc['included_chromosomes'],'E_ASSEMBLY','Probe chromosome outside declared signal domain')
    loaded['alignment'].update(info);loaded['genome_sizes']['sizes']=sizes
    return loaded


def validate_output(request,loaded,output,base):
    p=resolve(base,output['path']);require(p.is_relative_to(Path(base).resolve()) and p.is_file(),'E_OUTPUT','Missing local peaks')
    require(sha256(p)==output['sha256'],'E_OUTPUT','Output checksum mismatch')
    t=pd.read_csv(p,sep='\t',dtype={'peak_id':str,'chrom':str,'score_kind':str,'assembly':str})
    columns=['peak_id','chrom','start','end','score','score_kind','pvalue','qvalue','assembly']
    require(set(columns)<=set(t),'E_OUTPUT','Peak fields missing')
    if len(t)==0:return True  # A native no-peak result needs separate execution/fidelity evidence.
    ids(t.peak_id,'Peak IDs');d=request['inputs']['alignment'];sizes=loaded['genome_sizes']['sizes']
    require(t.assembly.eq(d['assembly']).all() and t.chrom.isin(d['included_chromosomes']).all(),'E_OUTPUT','Peak reference mismatch')
    for c in ('start','end'):
        v=pd.to_numeric(t[c],errors='coerce');require(np.isfinite(v).all() and (v%1==0).all(),'E_OUTPUT','Invalid integer coordinate')
    require((t.start>=0).all() and (t.end>t.start).all() and all(row.end<=sizes[row.chrom] for row in t.itertuples()),'E_OUTPUT','Out-of-reference peak')
    require(not t[['chrom','start','end']].duplicated().any(),'E_OUTPUT','Duplicate peak coordinates')
    require(list(zip(t.chrom,t.start,t.end))==sorted(zip(t.chrom,t.start,t.end)),'E_OUTPUT','Peaks must use lexical chromosome/start/end order')
    require(t.score_kind.notna().all() and t.score_kind.str.strip().ne('').all(),'E_OUTPUT','Native score meaning missing')
    for c in ('score','pvalue','qvalue'):
        v=pd.to_numeric(t[c],errors='coerce');require(v.notna().eq(t[c].notna()).all() and np.isfinite(v.dropna()).all(),'E_OUTPUT','Invalid statistic')
        if c!='score':require(v.dropna().between(0,1).all(),'E_OUTPUT','Probability outside [0,1]')
    require(t.qvalue.notna().all() and (t.qvalue<=request['parameters']['qvalue']).all(),'E_OUTPUT','Selected peaks must satisfy declared native q-value threshold')
    return True

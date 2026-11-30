"""Read a pinned R DataFrame serialization as data, without running R code.

Run with python -I -S and an independently installed rdata --reader-path.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def decode(source,output,reader_path):
    output=Path(output).resolve()
    if output.exists():raise FileExistsError('Use a fresh metadata export directory')
    output.mkdir(parents=True)
    sys.path.insert(0,str(Path(reader_path).resolve()))
    import rdata
    import pandas as pd
    import importlib.metadata
    receipt={'source':str(Path(source).resolve()),'source_sha256':digest(source),'reader_version':importlib.metadata.version('rdata'),'script_sha256':digest(__file__),'status':'failed','operation':'R serialization decoding only; downloaded R code is never evaluated'}
    try:
        x=rdata.read_rds(source)
        if not hasattr(x,'listData') or list(getattr(x,'class',[]))!=['DataFrame']:
            raise ValueError('E_ASSET_IDENTITY: expected a serialized R DataFrame, not an expression matrix')
        table=pd.DataFrame(x.listData,index=x.rownames)
        if len(table)!=int(x.nrows[0]) or not table.index.is_unique or set(table.columns)!={'label','donor','plate'}:
            raise ValueError('E_ASSET_IDENTITY: metadata rows/columns differ from declared resource')
        table.index.name='object_id';table.to_csv(output/'cell-metadata.tsv',sep='\t',na_rep='')
        receipt.update(status='passed',rows=len(table),columns=list(table.columns),output_sha256=digest(output/'cell-metadata.tsv'))
    except Exception as exc:
        receipt['error']=str(exc)
        raise
    finally:(output/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--reader-path',required=True);a=p.parse_args();decode(a.source,a.output,a.reader_path)

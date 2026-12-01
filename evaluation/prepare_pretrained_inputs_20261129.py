"""Preserve two complete public Baron donor captures for fixed-model inference."""
from pathlib import Path
from datetime import datetime,timezone
import sys,os,json
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
ROOT=Path(__file__).resolve().parents[1];CANDIDATE=ROOT/'.development/gpb-0.8.4rc8'
sys.path.insert(0,str(CANDIDATE));os.environ['BIOPACK_ROOT']=str(CANDIDATE)
from biopack.common import sha256,write_json,require
from biopack.validation import validate_inputs


def main():
    source=Path('D:/BioPack/formal-study-20261125/downloads-02')
    out=Path('D:/BioPack/gpb-capability-study-20261129/pretrained-inputs-01');out.mkdir(exist_ok=False)
    rows=[]
    selection=dict(selected_before_inference=True,accessions=['GSM2230757','GSM2230760'],
        selection_basis='First and fourth complete public donor captures in the existing four-donor Baron download; no cell sampling or feature filtering.',
        analysis_goal='Fixed pretrained cell embeddings, no training or annotation accuracy claim',
        overlap_disclosure='Baron data may occur in original model training/evaluation; this is packaging/runtime validation, not generalization benchmarking',
        created_utc=datetime.now(timezone.utc).isoformat())
    write_json(out/'selection.json',selection)
    schema=json.loads((CANDIDATE/'data_types/rna_count_matrix.schema.json').read_text())
    for donor in (1,4):
        accession=f'GSM{2230756+donor}';path=source/f'{accession}_human{donor}_umifm_counts.csv.gz'
        folder=out/accession;folder.mkdir();xs=[];metas=[];genes=None
        for frame in pd.read_csv(path,index_col=0,chunksize=256):
            cols=list(frame.columns[2:])
            if genes is None:genes=cols
            require(cols==genes,'E_ID','Source feature order differs')
            x=frame.iloc[:,2:].to_numpy(dtype=np.float64)
            require(np.isfinite(x).all() and (x>=0).all() and (x==np.floor(x)).all(),'E_SCALE','Source is not raw UMI counts')
            xs.append(sparse.csr_matrix(x.astype(np.int64)))
            metas.append(pd.DataFrame({'sample_id':accession,'donor_id':accession,'source_cell_id':frame.index},index=frame.index))
        a=ad.AnnData(sparse.vstack(xs,format='csr'),obs=pd.concat(metas),var=pd.DataFrame(index=genes))
        require(a.obs_names.is_unique and a.var_names.is_unique,'E_ID','Source IDs duplicated')
        d={k:v['const'] for k,v in schema['properties'].items() if 'const' in v}
        d.update(path='counts.h5ad',layer='X',species='Homo sapiens',feature_namespace='gene_symbol',feature_version='Baron2016_GEO_original_symbols',normalization='none')
        a.uns['biopack']={k:v for k,v in d.items() if k not in ('path','format')}
        a.uns['biopack'].update(evidence_kind='measured',source_accession=accession,source_sha256=sha256(path),conversion='CSV raw integer counts to sparse CSR h5ad; all source cells and genes preserved; labels excluded')
        a.write_h5ad(folder/'counts.h5ad',compression='gzip');d['sha256']=sha256(folder/'counts.h5ad')
        req=dict(protocol_version='1.0.0',contract_id='dimensionality_reduction/pretrained_rna_representation@1.0.0',inputs={'matrix':d},parameters={'batch_size':8},execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=7200,network=False))
        write_json(folder/'request.json',req);validate_inputs(req,folder)
        rows.append(dict(accession=accession,source=str(path),source_sha256=sha256(path),shape=list(a.shape),nonzeros=int(a.X.nnz),input=str(folder/'counts.h5ad'),input_sha256=d['sha256'],request=str(folder/'request.json'),request_sha256=sha256(folder/'request.json'),arbitrary_subsampling=False))
    write_json(out/'inputs.json',dict(selection=selection,datasets=rows,scientific_inference='not_run'))
    print([(x['accession'],x['shape']) for x in rows])

if __name__=='__main__':main()

"""Upstream published fragment fixture. Biological provenance incompletely documented.
This is NOT counted as independently verified real scATAC scientific acceptance.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import gzip
import urllib.request
import pandas as pd
from biopack.common import ROOT,write_json,sha256
from evaluation.make_fixtures import request

def main():
    out=ROOT/'examples/data/signac'; out.mkdir(parents=True,exist_ok=True)
    commit='12d1ff82774890b08e55b3101f36fab83e674b88'
    url=f'https://raw.githubusercontent.com/stuart-lab/signac/{commit}/inst/extdata/fragments.tsv.gz'
    original=out/'upstream-fragments.tsv.gz'
    urllib.request.urlretrieve(url,original)
    f=pd.read_csv(original,sep='\t',header=None,names=['chrom','start','end','barcode','multiplicity'])
    f=f.sort_values(['chrom','start','end','barcode']); target=out/'fragments.tsv'; f.to_csv(target,sep='\t',index=False,header=False)
    cp=out/'cells.tsv'; pd.DataFrame({'object_id':sorted(f.barcode.unique()),'sample_id':'upstream-fixture','barcode_namespace':'signac-test-fixture'}).to_csv(cp,sep='\t',index=False)
    windows=sorted({(c,int(s)//50000*50000) for c,s in zip(f.chrom,f.start)})
    rp=out/'regions.bed'; pd.DataFrame([[c,s,s+50000,f'{c}:{s}-{s+50000}'] for c,s in windows]).to_csv(rp,sep='\t',index=False,header=False)
    def desc(path,kind,fmt='tsv',**kw): return {'path':path.name,'format':fmt,'semantic_type':kind,'sha256':sha256(path),**kw}
    # Opaque fixture reference label, intentionally not a guessed human genome assembly.
    common={'assembly':'signac-upstream-fixture-reference-unverified','coordinates':'0-based-half-open','chromosome_style':'chr'}
    inputs={'fragments':desc(target,'atac_fragments',**common,barcode_namespace='signac-test-fixture',sorted=True,index=None,duplicates='collapsed',tn5_shift='applied'),'regions':desc(rp,'genomic_intervals','bed',**common,region_set_version='fixture-fixed50kb-v1'),'cells':desc(cp,'cell_metadata')}
    write_json(out/'regions.json',request('region_quantification/scatac_fragment_counts',inputs,{}))
    write_json(out/'qc.json',request('atac_qc/fragment_peak_qc',inputs,{'min_fragments':1,'min_frip':0}))
    write_json(out/'data-provenance.json',{'url':url,'commit':commit,'sha256':sha256(original),'kind':'upstream_test_fixture','biological_origin':'not_independently_verified','tn5_shift':'assumed from upstream fragments convention, requires source audit','region_kind':'fixed windows, not called peaks','qc_interpretation':'fraction in provided regions only; not biological FRiP acceptance','real_scientific_acceptance':False})
if __name__=='__main__': main()

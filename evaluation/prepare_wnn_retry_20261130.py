"""Separate development attempt: source navigation and public metadata evidence.

No edits to scientific inputs, original calls, output rules or tolerances.
The original failed classification and rc10 source remain immutable.
"""
from pathlib import Path
import hashlib,json,shutil,yaml
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts/gpb-capability-execution-20261130'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def main():
    old=ART/'wnn-selection-02';new=ART/'wnn-selection-03';new.mkdir(exist_ok=False)
    for f in old.iterdir():
        if f.is_file() and f.name!='lock.json':shutil.copyfile(f,new/f.name)
    dictionary={
      'document_type':'public_input_dictionary_and_adapter_lineage',
      'authorship':'BioPack developer, 2026-11-30; interpretation of published data format and frozen interface, not upstream Seurat output claims',
      'native_capability_evidence':'Use pinned Seurat/Signac code and documentation for scientific arguments and results; this dictionary cannot establish a scientific algorithm, statistic or successful execution.',
      'data_format':{
        'official_source':'https://www.10xgenomics.com/support/software/cell-ranger-arc/2.0/analysis/feature-barcode-matrices',
        'accessed':'2026-11-30',
        'literal_excerpt':'number of UMIs associated with the corresponding feature',
        'interpretation':'Cell Ranger ARC feature matrices contain raw molecule counts for Gene Expression and raw cut-site (insertion) counts for Peaks, without normalization. Peak coordinates are 0-based BED intervals. The barcode axis comes from a joint capture. These are not fragment counts, normalized expression or gene activity.',
        'upstream_workflow_link':'Signac 1.14.0 vignettes/pbmc_multiomic.Rmd reads the official joint feature matrix with Read10X_h5, places Gene Expression in RNA and Peaks in ATAC, then applies SCTransform and TF-IDF/SVD for WNN. This establishes use of that data representation; fragments/annotations used in the optional QC stages are not read by the selected matrix-only TFIDF/SVD/WNN route.',
        'coordinate_use':'In this route numeric ATAC feature counts go to RunTFIDF/RunSVD. Coordinates remain identity metadata; no region overlap or coordinate-sensitive operation is requested. Preserve original 0-based-half-open coordinates without shift or re-counting.'},
      'input_lineage':{
        'rna':'Select the declared counts layer; transpose sparse observations-by-features to features-by-cells, preserving values and stable IDs. RNA raw_counts unit=molecule and normalization=none are public data declarations checked against file metadata.',
        'atac':'Use the declared raw insertion X layer, transpose sparsely and align columns by the explicit pairs table. unit=insertion, normalization=none; do not binarize, divide by two or silently substitute fragments. Original RunTFIDF(method=1) supplies the documented internal transformation.',
        'pairs':'rna_id and atac_id are unique source object identities; sample_id is the capture/sample label. Reorder explicitly by rna_id in RNA input order and fetch atac_id and sample_id from that row. Matching barcode strings alone are not a pairing proof. Existing validators independently check source_cell_id and capture_id consistency when source_verified is declared.'},
      'output_lineage':{
        'obs/rna_id':'Adapter copies RNA input object IDs in original order.',
        'obs/atac_id':'Adapter copies pairs.atac_id after explicit pairs.rna_id alignment to RNA order; this is preserved input identity, not an inferred Seurat scientific output.',
        'obs/sample_id':'Adapter copies aligned pairs.sample_id, checked against both input modalities. No new donor or sample labels are inferred.',
        'uns/biopack':'Adapter writes semantic_type=joint_neighborhood_graph, scale=affinity, modality=rna_atac, source_contract_id from request.contract_id, pairing from request.inputs.pairs.pairing, and rna_sha256/atac_sha256/pairs_sha256 from validated request input digests. This is protocol provenance and must not be attributed to native Seurat.',
        'native_results':'X must preserve native wsnn; obsm/joint_umap must preserve native wnn.umap; obs/cluster must preserve native wsnn clusters. Cite pinned upstream source for these scientific results. This document cannot substitute for it.'},
      'validation':'Frozen biopack.paired_neighborhood input/output checks and independent original-method comparator remain unchanged. No reference results or expected numeric values are supplied to generation.'}
    write(new/'public-data-dictionary.json',dictionary)
    manifest=yaml.safe_load((new/'sources.yaml').read_text(encoding='utf8'))
    manifest['sources'].append(dict(id='public_data_dictionary',kind='document',path=str(new/'public-data-dictionary.json')))
    manifest['goal']+='\nPublic data dictionary separates original scientific results from adapter-owned identity/provenance. Use its literal evidence only for those public data/serialization responsibilities, not for native computations. Cite original pinned source for numeric parameters and native results. Original API documentation includes man/SCTransform.Rd, man/RunTFIDF.Rd and man/RunSVD.Rd. Preserve missing information honestly. Do not restrict legal input dimensions or identifiers to the supplied validation examples.'
    (new/'sources.yaml').write_text(yaml.safe_dump(manifest,allow_unicode=True,sort_keys=False),encoding='utf8')
    driver=ROOT/'evaluation/run_remaining_capability_20261130_v4.py'
    code=(ROOT/'evaluation/run_remaining_capability_20261130_v3.py').read_text(encoding='utf8').replace('gpb-0.8.4rc10','gpb-0.8.4rc14')
    assert not driver.exists();driver.write_text(code,encoding='utf8')
    lock=json.loads((old/'lock.json').read_text(encoding='utf8'));files={}
    for name,digest in lock['files'].items():
        p=Path(name)
        if 'gpb-0.8.4rc10' in name:
            changed=Path(name.replace('gpb-0.8.4rc10','gpb-0.8.4rc14'));files[str(changed)]=sha(changed)
        elif p.parent==old:
            files[str(new/p.name)]=sha(new/p.name)
        elif p.name=='run_remaining_capability_20261130_v2.py':
            files[str(driver)]=sha(driver)
        else:
            assert sha(p)==digest, f'Frozen prerequisite changed: {p}'
            files[name]=digest
    for p in (new/'public-data-dictionary.json',Path(__file__),old/'lock.json'):
        files[str(p)]=sha(p)
    # Include all current controller code, even if it did not exist in rc10.
    core=ROOT/'.development/gpb-0.8.4rc14'
    for p in (core/'biopack').rglob('*.py'):files[str(p)]=sha(p)
    lock.update(files=files,created_utc=datetime.now(timezone.utc).isoformat(),parent_lock_sha256=sha(old/'lock.json'),
      development_change='rc14 literal R/S3 navigation plus balanced retrieval; public metadata/producer evidence added; runtime staging on D. Scientific requests, original calls, comparison tolerances and interfaces unchanged. Prior classification failure retained.',
      automatic_unseen_claim=False)
    write(new/'lock.json',lock)
    print(json.dumps({'selection':str(new),'lock_sha256':sha(new/'lock.json'),'driver_sha256':sha(driver)}))

if __name__=='__main__':main()

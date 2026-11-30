"""Build the distributable recommendation knowledge snapshot from the reviewed survey."""
import argparse, hashlib, json
from pathlib import Path

FIELDS = ('method_id method_name aliases domains category main_use secondary_tasks input_data output_data pairing assets primary_doi paper_title publication_year journal citation_count citation_source citation_retrieved_on paper_url code_url official_docs_url additional_docs_urls platform gpu_requirement gpu_notes gpu_evidence_urls latest_version version_component version_kind version_source software_checked_on software_metadata_notes').split()

def main():
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=root/'research/omics-methods-2026-11-24/deliverables/methods.json');p.add_argument('--output',type=Path,default=root/'biopack/advisor/data/catalog.json');a=p.parse_args()
    from biopack.advisor.importer import load_rows
    data=a.source.read_bytes();rows=load_rows(a.source)
    assert len({r['method_id'] for r in rows})==len(rows)
    assert all(r['paper_url'] and r['main_use'] and r['domains'] for r in rows)
    result={'version':'2026-11-24.1','as_of':'2026-11-24','source':'六类组学方法文献目录','source_sha256':hashlib.sha256(data).hexdigest(),'scope':['scrna','scatac','spatial','rna_atac','bulk_rna','bulk_atac'],'methods':[{k:r.get(k) for k in FIELDS} for r in rows],'notice':'文献与官方文档知识快照；不代表已安装、已通过输入验证或已离线执行。引用次数不作为适用性排名分数。'}
    result['collection_files']=[{'name':a.source.name,'format':a.source.suffix[1:],'sha256':result['source_sha256']}]
    if a.source.suffix.lower()=='.json':
        for workbook in a.source.parent.glob('*.xlsx'):
            result['collection_files'].append({'name':workbook.name,'format':'xlsx','sha256':hashlib.sha256(workbook.read_bytes()).hexdigest(),'relation':'companion workbook; values must be re-imported after edits'})
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(f'Imported {len(rows)} methods; source SHA256 {result["source_sha256"]}')
if __name__=='__main__':main()

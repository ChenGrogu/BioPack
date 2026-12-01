"""Export methods and physical/semantic input descriptions from actual bundles.

This is a descriptive supplement. Header inspection does not replace the
recorded scientific input checks, and unmeasured dimensions stay null.
"""
from pathlib import Path
import argparse,csv,hashlib,json,sys
import h5py
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from evaluation.capability_delivery_examples import interface_definition

def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def table(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t',extrasaction='ignore');writer.writeheader();writer.writerows(rows)

def main():
    p=argparse.ArgumentParser();p.add_argument('--index',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    index=read(a.index);assert index['selected_methods']==len(index['methods'])==14
    methods=[];inputs=[];documents=[]
    for method in index['methods']:
        row={k:method.get(k) for k in ['group','method','version','workflow','contract_id','analysis_status','delivery_status','image_id']}
        if method.get('bundle'):
            bundle=Path(method['bundle']);assert sha(bundle)==method['bundle_sha256']
            interface_path=interface_definition(bundle);spec=read(interface_path)
            assert spec['contract_id']==method['contract_id']
            row.update(input_roles='; '.join(x['role']+': '+x['type'] for x in spec['inputs']),
                output_description=json.dumps(spec['outputs'],ensure_ascii=False),scope=spec['scope'],excludes=spec['excludes'],interface_lifecycle=spec['lifecycle'])
            documents.append(dict(method=method['method'],bundle=str(bundle),interface=str(interface_path),interface_sha256=sha(interface_path),definition=spec))
            for example in method.get('examples',[]):
                path=bundle.parent/example;request=read(path);assert request['contract_id']==spec['contract_id']
                for role,description in request['inputs'].items():
                    if not isinstance(description,dict) or 'path' not in description:continue
                    source=Path(description['path'])
                    if not source.is_absolute():source=(path.parent/source).resolve()
                    item=dict(method=method['method'],example=example,request_sha256=sha(path),role=role,
                        path=str(source),format=description.get('format'),semantic_type=description.get('semantic_type'),
                        scale=description.get('scale'),unit=description.get('unit'),observation_unit=description.get('observation_unit'),
                        layer=description.get('layer'),modality=description.get('modality'),input_sha256_declared=description.get('sha256'),
                        signal_unit=description.get('signal_unit'),axis=description.get('axis'),assembly=description.get('assembly'),
                        coordinate_convention=description.get('coordinate_convention'),starting_material=description.get('starting_material'),
                        observations=None,features=None,dimension_source=None)
                    if item['format']=='h5ad':
                        with h5py.File(source,'r') as h:
                            item.update(observations=len(h['obs'][h['obs'].attrs['_index']]),features=len(h['var'][h['var'].attrs['_index']]),dimension_source='h5ad observation/feature indexes')
                    inputs.append(item)
        methods.append(row)
    out=Path(a.output);out.mkdir(exist_ok=False)
    table(out/'methods.tsv',methods,['group','method','version','workflow','contract_id','analysis_status','delivery_status','input_roles','scope','excludes','output_description','interface_lifecycle','image_id'])
    table(out/'example-inputs.tsv',inputs,['method','example','request_sha256','role','format','semantic_type','modality','scale','unit','signal_unit','observation_unit','layer','axis','assembly','coordinate_convention','starting_material','observations','features','dimension_source','input_sha256_declared','path'])
    (out/'interfaces.json').write_text(json.dumps(documents,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'report.json').write_text(json.dumps(dict(status='exported_descriptive_interface_tables',index=str(Path(a.index).resolve()),index_sha256=sha(a.index),methods=len(methods),bundle_interfaces=len(documents),example_input_rows=len(inputs),scope='Actual delivered examples and declared semantics, with h5ad header dimensions. Not all historical datasets, not a new validation, and not complete-profile lifecycle promotion.'),indent=2)+'\n',encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({p.name:sha(p) for p in out.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(len(methods),'methods;',len(inputs),'example inputs')

if __name__=='__main__':main()

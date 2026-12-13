"""Prepare alternative matrix formats, then run the unchanged method interface.

Every input conversion is explicit in --formats; scientific descriptors come
from the original request and remain unchanged. Output matrices can be converted
without replacing the original validated result files.
"""
import argparse,copy,json,hashlib,subprocess,sys
from pathlib import Path


def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def write(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def resolve_paths(value,base):
    if isinstance(value,dict):
        for k,v in value.items():
            if k=='path' and isinstance(v,str):value[k]=str((base/v).resolve())
            else:resolve_paths(v,base)
    elif isinstance(value,list):
        for v in value:resolve_paths(v,base)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--request',type=Path,required=True);p.add_argument('--formats',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--runtime',choices=['docker','singularity','apptainer'],default='docker');p.add_argument('--component',type=Path)
    args=p.parse_args(argv);root=Path(__file__).resolve().parent;original=read(args.request);request=copy.deepcopy(original);formats=read(args.formats)
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
    resolve_paths(request,args.request.resolve().parent)
    prepared=output/'prepared';prepared.mkdir();conversions=[]
    converter=[sys.executable,str(root/'convert.py')];runtime=['--runtime',args.runtime]
    if args.component:runtime+=['--component',str(args.component.resolve())]
    for role,rule in formats.get('inputs',{}).items():
        if not role.replace('_','').isalnum():raise ValueError('Invalid input role')
        descriptor=request['inputs'][role]
        if descriptor.get('format')!='h5ad':raise ValueError('This wrapper only prepares matrix roles whose frozen interface requires h5ad')
        source=(args.formats.resolve().parent/rule['path']).resolve(strict=True)
        if not rule.get('sha256') or sha(source)!=rule['sha256']:raise ValueError('Alternative input checksum mismatch')
        if descriptor.get('layer','X')!='X' and descriptor.get('layer')!=rule.get('spec',{}).get('layer'):
            # Formats such as plain CSV have no named layers. A deterministic
            # alias is allowed only when declared by the user, never guessed.
            if rule.get('output_layer')!=descriptor['layer']:raise ValueError('Declare output_layer matching the frozen request layer')
        spec=copy.deepcopy(rule.get('spec',{}));spec['output_format']='h5ad'
        semantics={k:v for k,v in descriptor.items() if k in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization','reference_assembly')}
        for k,v in semantics.items():
            if k in spec.get('semantics',{}) and spec['semantics'][k]!=v:raise ValueError('Conversion mapping conflicts with request semantics')
        spec['semantics']=semantics
        if rule.get('output_layer'):spec['output_layer']=rule['output_layer']
        spec_path=prepared/(role+'.json');write(spec_path,spec);dest=prepared/role
        subprocess.run([*converter,'convert','--input',str(source),'--output',str(dest),'--spec',str(spec_path),*runtime],check=True)
        matrix=dest/'converted.h5ad';descriptor.update(path=str(matrix),sha256=sha(matrix))
        conversions.append({'role':role,'source_sha256':rule['sha256'],'converted_sha256':sha(matrix),'receipt':str(dest/'conversion.json')})
    request_path=prepared/'request.json';write(request_path,request)
    write(output/'format-preparation.json',{'original_request_sha256':sha(args.request),'prepared_request_sha256':sha(request_path),'conversions':conversions,'interface_id':request['contract_id']})
    subprocess.run([sys.executable,str(root/'run.py'),'--request',str(request_path),'--output',str(output/'analysis'),'--runtime',args.runtime],check=True)
    for i,rule in enumerate(formats.get('outputs',[])):
        source=(output/'analysis'/rule['path']).resolve(strict=True)
        if not source.is_relative_to(output/'analysis') or source.suffix.lower()!='.h5ad':raise ValueError('Only validated h5ad matrix outputs can use this conversion route')
        spec_path=prepared/f'output-{i}.json';write(spec_path,rule['spec'])
        subprocess.run([*converter,'convert','--input',str(source),'--output',str(output/f'converted-output-{i}'),'--spec',str(spec_path),*runtime],check=True)
    print(json.dumps({'status':'passed','output':str(output),'original_results_preserved':True}));return 0


if __name__=='__main__':raise SystemExit(main())

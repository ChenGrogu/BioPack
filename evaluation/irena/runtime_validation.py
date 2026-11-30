import sys
from pathlib import Path
from biopack.common import read_json,write_json,sha256
from biopack.execution import run,get_tool
root=Path(__file__).resolve().parents[2];runtime=sys.argv[1]
assert runtime in ('apptainer','singularity')
folder=root/f'artifacts/irena-{runtime}-01';folder.mkdir(exist_ok=True)
helper='biopack/sif-builder:1.5.5' if runtime=='apptainer' else 'biopack/singularity-helper:4.6.0'
records=[]
for stage in ('trajectory','modules','grn','refinement','module_network'):
    request=root/'artifacts/irena-workflow-docker-01'/stage/'request.json'
    tool=read_json(request)['contract_id'].split('/')[0]
    out=folder/stage
    if (out/'result.json').is_file():result=read_json(out/'result.json')
    else:
        metadata=get_tool('irena-'+tool.replace('_','-'))
        result=run(metadata['tool_id'],request,out,runtime,str(root/'artifacts/irena-delivery/image.sif'),tool_record=metadata,runtime_helper=helper)
    records.append({'stage':stage,'status':result['status'],'request_sha256':sha256(request),'result':str(out/'result.json'),'errors':result.get('errors',[])})
    write_json(folder/'validation.json',{'runtime':runtime,'execution_mode':'native SIF in non-root Linux Docker helper; not bare-metal HPC','cases':records})
    print(stage,result['status'],flush=True)

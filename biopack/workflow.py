"""Explicit task DAGs. Connections are checked by the same public input validators.

No implicit transformations: a connection changes only path/checksum. All scientific
metadata must already agree with the downstream descriptor and actual file content.
"""
import copy
from pathlib import Path
import re
import yaml
from biopack.common import require,read_json,write_json,resolve,sha256
from biopack.execution import run
from biopack.packaging.controller import run_bundle
from biopack.validation import validate_inputs

def order_nodes(nodes):
    lookup={n['id']:n for n in nodes}
    require(len(lookup)==len(nodes) and len(nodes)>0,'E_WORKFLOW','Empty/duplicate workflow nodes')
    for key in lookup: require(re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]*',key),'E_WORKFLOW','Unsafe node ID')
    result=[]; pending=dict(lookup)
    while pending:
        ready=[n for n in pending.values() if all(e['from'] in result for e in n.get('connections',{}).values())]
        require(ready,'E_WORKFLOW','Cycle or missing upstream node')
        for node in ready: result.append(node['id']); del pending[node['id']]
    return [lookup[key] for key in result]

def workflow(manifest,output,runtime='docker',runtime_helper=None):
    manifest=Path(manifest).resolve(); folder=Path(output).resolve()
    require(not folder.exists() or not any(folder.iterdir()),'E_OUTPUT_EXISTS','Workflow output must be new')
    config=yaml.safe_load(manifest.read_text(encoding='utf-8')); nodes=order_nodes(config['nodes'])
    folder.mkdir(parents=True,exist_ok=True); results={}; record={'status':'running','manifest_sha256':sha256(manifest),'nodes':{},'connections':[]}
    for node in nodes:
        key=node['id']; node_dir=folder/key; node_dir.mkdir()
        try:
            request_path=resolve(manifest.parent,node['request']); req=copy.deepcopy(read_json(request_path))
            for desc in req['inputs'].values():
                desc['path']=str(resolve(request_path.parent,desc['path']))
                if desc.get('index'): desc['index']=str(resolve(request_path.parent,desc['index']))
            for role,edge in node.get('connections',{}).items():
                require(role in req['inputs'],'E_WORKFLOW','Unknown target input role')
                upstream=results[edge['from']]; require(upstream['status']=='passed','E_UPSTREAM','Upstream task did not pass')
                port=edge.get('output','core'); require(port in upstream['outputs'],'E_WORKFLOW','Unknown output port')
                core=upstream['outputs'][port]
                require(core['format']==req['inputs'][role]['format'],'E_INCOMPATIBLE','Physical formats differ; explicit conversion task required')
                path=folder/edge['from']/'result'/core['path']
                require(sha256(path)==core['sha256'],'E_CHECKSUM','Upstream artifact changed')
                req['inputs'][role].update(path=str(path),sha256=core['sha256'])
                record['connections'].append({'from':edge['from'],'to':key,'role':role,'sha256':core['sha256'],'transformation':None})
            # This includes scales, observed/predicted meaning, axes and identity checks.
            validate_inputs(req,request_path.parent)
            resolved=node_dir/'request.json'; write_json(resolved,req)
            require(('bundle' in node)!=('tool' in node),'E_WORKFLOW','Specify exactly one tool or bundle')
            result=run_bundle(resolve(manifest.parent,node['bundle']),resolved,node_dir/'result',runtime,runtime_helper) if 'bundle' in node else run(node['tool'],resolved,node_dir/'result',runtime,node.get('image'),runtime_helper=runtime_helper)
            results[key]=result; record['nodes'][key]={'status':result['status'],'request_sha256':sha256(resolved),'output':str(node_dir/'result'),'errors':result.get('errors',[])}
        except Exception as exc:
            results[key]={'status':'failed'}; record['nodes'][key]={'status':'failed','error':{'code':getattr(exc,'code','E_WORKFLOW'),'message':str(exc)}}
        write_json(folder/'workflow.json',record)
    record['status']='passed' if all(n['status']=='passed' for n in record['nodes'].values()) else 'failed'
    write_json(folder/'workflow.json',record); return record

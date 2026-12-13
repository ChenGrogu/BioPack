import argparse
import json
import os
from pathlib import Path
import sys
from biopack.common import ROOT,BioPackError,catalog,contract,read_json,write_json,tools_registry,require
from biopack.validation import validate_inputs

def print_json(value): print(json.dumps(value,indent=2,ensure_ascii=False))

def main(argv=None):
    supplied = list(sys.argv[1:] if argv is None else argv)
    if supplied and supplied[0] == 'market':
        from biopack.market.cli import main as market_main
        return market_main(supplied[1:])
    if supplied and supplied[0] == 'web':
        from biopack.web.server import serve
        return serve(supplied[1:])
    parser=argparse.ArgumentParser(prog='biopack'); sub=parser.add_subparsers(dest='command',required=True)
    doctor=sub.add_parser('doctor',help='Check installation and container backends without changing configuration');doctor.add_argument('--output')
    kb=sub.add_parser('knowledge',help='Build/query the offline, versioned method vector index')
    kb.add_argument('action',choices=['index','search','ingest','refresh']);kb.add_argument('--query',default='');kb.add_argument('--root');kb.add_argument('--sources');kb.add_argument('--domain',action='append',default=[]);kb.add_argument('--output')
    arena=sub.add_parser('arena',help='Freeze/run a development comparison with existing fixed adapters')
    arena.add_argument('action',choices=['freeze','run']);arena.add_argument('--manifest');arena.add_argument('--lock');arena.add_argument('--output',required=True)
    cat=sub.add_parser('catalog'); cs=cat.add_subparsers(dest='action',required=True); cs.add_parser('list'); show=cs.add_parser('show'); show.add_argument('--contract',required=True); cs.add_parser('check')
    examples=cs.add_parser('verify-examples',help='Run installed synthetic content examples; no method analysis'); examples.add_argument('--contract'); examples.add_argument('--output')
    ts=sub.add_parser('tools'); ts.add_argument('action',choices=['list','register']); ts.add_argument('--contract'); ts.add_argument('--bundle')
    env=sub.add_parser('environments'); env.add_argument('action',choices=['index','list','match']); env.add_argument('--software'); env.add_argument('--requirements'); env.add_argument('--output')
    ev=sub.add_parser('evidence',help='Read-only version-scoped evidence retrieval'); ev.add_argument('--job',required=True);ev.add_argument('--query',required=True);ev.add_argument('--source');ev.add_argument('--revision');ev.add_argument('--limit',type=int,default=8);ev.add_argument('--output')
    rel=sub.add_parser('relations',help='Inspect a bounded evidence-backed relationship neighborhood');rel.add_argument('--job',required=True);rel.add_argument('--node',required=True);rel.add_argument('--depth',type=int,default=1);rel.add_argument('--limit',type=int,default=40);rel.add_argument('--output')
    pl=sub.add_parser('plan-check',help='Validate frozen mappings and real request contents without building');pl.add_argument('--plan',required=True);pl.add_argument('--request',action='append',required=True);pl.add_argument('--output',required=True)
    pl.add_argument('--interfaces',help='The frozen interface-configuration.json or YAML used by this plan')
    va=sub.add_parser('validate'); va.add_argument('--request',required=True)
    it=sub.add_parser('interfaces'); it.add_argument('action',choices=['defaults','check','compile']); it.add_argument('--file'); it.add_argument('--output')
    cl=sub.add_parser('classify'); cl.add_argument('--sources',required=True); cl.add_argument('--output',required=True)
    cl.add_argument('--engine',choices=['agent','rules'],default='agent'); cl.add_argument('--goal'); cl.add_argument('--config')
    bu=sub.add_parser('build'); bu.add_argument('--sources'); bu.add_argument('--auto-classify',action='store_true'); bu.add_argument('--output',required=True); bu.add_argument('--goal'); bu.add_argument('--config'); bu.add_argument('--resume',action='store_true')
    pack=sub.add_parser('package'); pack.add_argument('--sources',required=True); pack.add_argument('--goal'); pack.add_argument('--config'); pack.add_argument('--output',required=True); pack.add_argument('--resume',action='store_true')
    native=sub.add_parser('environment-build',help='Build original software separately from standard-interface qualification');native.add_argument('--sources',required=True);native.add_argument('--goal',required=True);native.add_argument('--config',required=True);native.add_argument('--output',required=True)
    flow=sub.add_parser('workflow'); flow.add_argument('--manifest',required=True); flow.add_argument('--output',required=True); flow.add_argument('--runtime',choices=['local','docker','apptainer','singularity'],default='docker')
    flow.add_argument('--runtime-helper',help='Optional Linux helper image for native SIF on Windows; recorded separately from bare-metal execution')
    sub.add_parser('web',help='Open the local web console (biopack web --help)')
    delivery=sub.add_parser('deliver'); delivery.add_argument('--bundle',required=True)
    run=sub.add_parser('run'); selection=run.add_mutually_exclusive_group(required=True); selection.add_argument('--tool'); selection.add_argument('--bundle'); run.add_argument('--request',required=True); run.add_argument('--runtime',choices=['local','docker','apptainer','singularity'],default='docker'); run.add_argument('--output',required=True); run.add_argument('--image')
    run.add_argument('--runtime-helper',help='Optional Docker image containing a native SIF runtime; records nested-runtime evidence')
    args=parser.parse_args(argv)
    try:
        if args.command=='knowledge':
            from biopack.advisor.vector_index import MethodIndex
            index=MethodIndex(args.root)
            if args.action=='ingest':
                require(args.sources,'E_PARAMETER','--sources requires a pinned sources.json snapshot')
                result=index.ingest_sources(read_json(args.sources))
            elif args.action=='index':result=index.ensure()[1]
            elif args.action=='refresh':
                from biopack.packaging.environments import list_environments
                result={'ingested':index.ingest_environments(list_environments()),'index':index.ensure()[1]}
            else:result=index.search(args.query,args.domain)
            if args.output:write_json(args.output,result)
        elif args.command=='arena':
            from biopack.arena import freeze,execute
            require(args.manifest if args.action=='freeze' else args.lock,'E_PARAMETER','--manifest (freeze) or --lock (run) required')
            result=freeze(args.manifest,args.output) if args.action=='freeze' else execute(args.lock,args.output)
        elif args.command=='doctor':
            from biopack.doctor import diagnose
            result=diagnose()
            if args.output:write_json(args.output,result)
        elif args.command=='interfaces':
            import yaml
            from biopack.interfaces.registry import default_pack,validate_config,compile_definition
            if args.action=='defaults': result=default_pack()
            else:
                require(args.file,'E_PARAMETER','--file required')
                config=validate_config(yaml.safe_load(Path(args.file).read_text(encoding='utf-8')))
                result={'status':'passed','configuration':config,'compiled':[compile_definition(d) for d in config.get('contracts',[])]}
            if args.output:write_json(args.output,result)
        elif args.command=='catalog':
            if args.action=='list': result=[{k:s[k] for k in ('contract_id','domains','priority','lifecycle')} for s in catalog()]
            elif args.action=='show': result=contract(args.contract)
            elif args.action=='verify-examples':
                from biopack.catalog_examples import verify
                result=verify(args.contract)
                if args.output:write_json(args.output,result)
            else:
                from biopack.integrity import check
                result=check()
        elif args.command=='tools':
            if args.action=='register':
                from biopack.registry import register_bundle
                require(args.bundle,'E_PARAMETER','--bundle required for registration'); result=register_bundle(args.bundle)
            else: result=[t for t in tools_registry() if not args.contract or t['contract_id']==args.contract]
        elif args.command=='environments':
            from biopack.packaging.environments import index_registered,list_environments,find_candidates
            if args.action=='index':result=index_registered()
            elif args.action=='list':result=list_environments(args.software)
            else:
                require(args.requirements,'E_PARAMETER','--requirements JSON required'); result=find_candidates(read_json(args.requirements))
            if args.output:write_json(args.output,result)
        elif args.command=='evidence':
            from biopack.packaging.evidence import query_index
            result=query_index(Path(args.job).resolve(),args.query,args.source,args.revision,args.limit)
            if args.output:write_json(args.output,result)
        elif args.command=='plan-check':
            from biopack.packaging.contracts import preflight
            from biopack.interfaces.registry import interface_scope,active_config
            import yaml
            config=yaml.safe_load(Path(args.interfaces).read_text(encoding='utf-8')) if args.interfaces else active_config()
            with interface_scope(config):result=preflight(read_json(args.plan),args.request,args.output)
        elif args.command=='relations':
            from biopack.packaging.evidence import related_records
            result=related_records(args.job,args.node,args.depth,args.limit)
            if args.output:write_json(args.output,result)
        elif args.command=='validate':
            s,_=validate_inputs(read_json(args.request),Path(args.request).resolve().parent); result={'status':'passed','contract_id':s['contract_id'],'lifecycle':s['lifecycle']}
        elif args.command=='classify':
            if args.engine=='rules':
                from biopack.classifier import classify
                result=classify(args.sources,args.output)
            else:
                from biopack.packaging.controller import classify_only
                result=classify_only(args.sources,args.output,args.goal,args.config)
        elif args.command=='deliver':
            from biopack.packaging.delivery import prepare_delivery
            result=prepare_delivery(args.bundle)
        elif args.command=='workflow':
            from biopack.workflow import workflow
            result=workflow(args.manifest,args.output,args.runtime,args.runtime_helper)
        elif args.command=='environment-build':
            from biopack.packaging.native_environment import package_native
            result=package_native(args.sources,args.output,args.goal,args.config)
        elif args.command=='package' or (args.command=='build' and args.sources):
            from biopack.packaging.controller import package
            result=package(args.sources,args.output,args.goal,args.config,args.resume)
        elif args.command=='build':
            from biopack.execution import build
            result=build(args.output)
        else:
            if args.bundle:
                from biopack.packaging.controller import run_bundle
                result=run_bundle(args.bundle,args.request,args.output,args.runtime,args.runtime_helper)
            else:
                from biopack.execution import run
                result=run(args.tool,args.request,args.output,args.runtime,args.image,runtime_helper=args.runtime_helper)
        print_json(result)
        return 1 if isinstance(result,dict) and (result.get('status') in ('failed','blocked','partial') or result.get('oci',{}).get('status')=='failed') else 0
    except (BioPackError,OSError,ValueError) as exc:
        print_json({'status':'failed','code':getattr(exc,'code','E_IO'),'message':str(exc)}); return 1

def biotool():
    p=argparse.ArgumentParser(prog='biotool'); sub=p.add_subparsers(dest='command',required=True)
    de=sub.add_parser('describe'); de.add_argument('--json',action='store_true')
    va=sub.add_parser('validate'); va.add_argument('--request',required=True)
    ru=sub.add_parser('run'); ru.add_argument('--request',required=True); ru.add_argument('--output',required=True)
    cv=sub.add_parser('convert'); cv.add_argument('--input',required=True); cv.add_argument('--output',required=True); cv.add_argument('--spec',required=True)
    args=p.parse_args(); name=os.environ.get('BIOPACK_TOOL')
    try:
        from biopack.execution import get_tool,execute
        if args.command=='describe': result=get_tool(name) if name else {'protocol_version':'1.0.0','capabilities':tools_registry()}
        elif args.command=='validate':
            req=read_json(args.request)
            if name: get_tool(name,req['contract_id'])
            validate_inputs(req,Path(args.request).resolve().parent); result={'status':'passed'}
        elif args.command=='convert':
            from biopack.conversion.engine import convert
            result=convert(Path(args.input),Path(args.output),read_json(args.spec))
        else:
            if not name:
                req=read_json(args.request)
                matches=[t for t in tools_registry() if t['contract_id']==req.get('contract_id')]
                require(len(matches)==1,'E_TOOL','Select a capability with BIOPACK_TOOL when the request matches zero or multiple methods')
                name=matches[0]['tool_id']
            require(name,'E_TOOL','BIOPACK_TOOL environment selects the external capability')
            result=execute(name,args.request,args.output,'container')
        print_json(result); return int(result.get('status')=='failed')
    except Exception as exc:
        print_json({'status':'failed','code':getattr(exc,'code','E_EXECUTION'),'message':str(exc)}); return 1

if __name__=='__main__': sys.exit(main())

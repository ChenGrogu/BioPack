"""Small CLI for the same project REST tools; no direct scientific execution."""
import argparse
import json
from biopack.web.client import Client

p=argparse.ArgumentParser()
p.add_argument('--connection',required=True)
p.add_argument('action',choices=['create','context','tools','call','upload','material'])
p.add_argument('--project');p.add_argument('--session');p.add_argument('--title',default='研究项目')
p.add_argument('--json',help='JSON file containing tool call or material, never shell code')
p.add_argument('--file',help='User-selected input file')
args=p.parse_args();client=Client(args.connection)
if args.action=='create':
    project=client.call('POST','/projects',{'title':args.title})
    result={'project':project,'session':client.call('POST',f"/projects/{project['id']}/sessions",{'title':'研究任务'})}
elif args.action=='tools':result=client.call('GET','/workbench/tools')
elif args.action=='context':result=client.call('GET',f'/projects/{args.project}/sessions/{args.session}/context')
elif args.action=='upload':result=client.upload(args.file,project_id=args.project)
else:
    from pathlib import Path
    body=json.loads(Path(args.json).read_text(encoding='utf-8'))
    result=client.call('POST',f'/projects/{args.project}/'+('calls' if args.action=='call' else 'materials'),body)
print(json.dumps(result,ensure_ascii=False,indent=2))

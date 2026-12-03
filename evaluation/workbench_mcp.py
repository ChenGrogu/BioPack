"""Real MCP transport against a chosen isolated service, without analysis submission."""
import asyncio,json,os,sys,uuid,argparse
from pathlib import Path
from mcp.client import ClientSession
from mcp.client.stdio import stdio_client,StdioServerParameters
from biopack.web.client import Client
from biopack.common import write_json

async def main():
    p=argparse.ArgumentParser();p.add_argument('--connection',required=True);p.add_argument('--output',required=True);p.add_argument('--python',required=True)
    args=p.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    client=Client(args.connection);before=client.call('GET','/jobs')
    project=client.call('GET','/projects')[0]['id'];session_id=client.call('GET',f'/projects/{project}/sessions')[0]['id']
    env={**os.environ,'BIOPACK_CONNECTION_FILE':str(Path(args.connection).resolve())}
    def unpack(result):
        assert not result.is_error,result
        values=[json.loads(c.text) for c in result.content if c.type=='text']
        # This SDK sends a list as one TextContent per item, not a single JSON list.
        return values[0] if len(values)==1 else values
    with (out/'stderr.log').open('w',encoding='utf-8') as log:
        async with stdio_client(StdioServerParameters(command=args.python,args=['-I','-m','biopack.mcp_server'],env=env),errlog=log) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await session.initialize();names=[t.name for t in (await session.list_tools()).tools]
                assert {'research_projects','research_context','research_tool_catalog','research_tool_call','research_upload','research_material','research_calls'}<=set(names)
                context=unpack(await session.call_tool('research_context',{'project_id':project,'session_id':session_id}))
                assert context['project']['id']==project
                wire=await session.call_tool('research_tool_catalog',{})
                write_json(out/'catalog-wire.json',wire.model_dump(mode='json',by_alias=True))
                tools=unpack(wire)
                expected = {
                    'paper_read', 'source_search', 'method_search', 'method_select',
                    'environment_candidates', 'input_inspect', 'input_check',
                    'source_discover', 'packaging_submit', 'environment_build',
                    'method_run', 'job_status', 'job_logs', 'job_cancel',
                    'artifact_list', 'result_export', 'experience_capture',
                    'experience_candidates', 'agent_plan',
                }
                actual = {tool['name'] for tool in tools}
                assert len(tools) == len(expected) and actual == expected, {
                    'missing': sorted(expected - actual), 'unexpected': sorted(actual - expected),
                    'duplicate_count': len(tools) - len(actual),
                }
                result=unpack(await session.call_tool('research_tool_call',{'project_id':project,'session_id':session_id,'request_id':uuid.uuid4().hex,'tool':'method_search','arguments':{'query':'edger'}}))
                assert result['status']=='passed' and result['result']['bundles']
                assert {j['id'] for j in before}=={j['id'] for j in client.call('GET','/jobs')}
                write_json(out/'report.json',{'status':'passed','tools':names,'workbench_tools':len(tools),'records_restored':len(context['records']),'project_id':project,'jobs_created':0,'scope':'Actual installed MCP stdio, project retrieval and method search; no analysis or model call'})
                print('passed')

if __name__=='__main__':asyncio.run(main())

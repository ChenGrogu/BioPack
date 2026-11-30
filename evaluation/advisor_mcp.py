"""Exercise the real stdio bridge and local service, without model calls or builds."""
import asyncio
import json
import sys
import time
from biopack.common import ROOT,write_json
from biopack.web.client import Client
from mcp.client import ClientSession
from mcp.client.stdio import stdio_client,StdioServerParameters

def value(result):
    assert not result.is_error,result
    return json.loads(next(c.text for c in result.content if c.type=='text'))

async def main():
    before=Client().call('GET','/jobs')
    params=StdioServerParameters(command=sys.executable,args=['-m','biopack.mcp_server'],cwd=str(ROOT))
    with (ROOT/'artifacts/advisor-mcp.stderr.log').open('w',encoding='utf8') as log:
        async with stdio_client(params,errlog=log) as (read,write):
            async with ClientSession(read,write) as session:
                initialized=await session.initialize()
                names=[t.name for t in (await session.list_tools()).tools]
                assert {'recommendation_catalog','consult_methods','consultation_details','recommendation_package_draft'}<=set(names)
                catalog=value(await session.call_tool('recommendation_catalog',{}));assert catalog['method_count']==464
                created=value(await session.call_tool('consult_methods',{'message':'scRNA原始counts，只有CPU，想用Scanpy做完整流程','mode':'local'}))
                start=time.monotonic()
                while time.monotonic()-start<45:
                    conversation=value(await session.call_tool('consultation_details',{'conversation_id':created['conversation_id']}))
                    turn=conversation['turns'][-1]
                    if turn['status'] not in ('queued','running'):break
                    await asyncio.sleep(.5)
                assert turn['status']=='completed'
                chosen=turn['result']['recommendations'][0]['method_id']
                draft=value(await session.call_tool('recommendation_package_draft',{'conversation_id':conversation['id'],'method_id':chosen}))
                assert draft['mode']=='package' and draft['goal']
                assert Client().call('GET','/jobs')==before
                report={'status':'passed','tools':names,'tool_count':len(names),'protocol':initialized.model_dump(mode='json',by_alias=True)['protocolVersion'],'catalog_method_count':catalog['method_count'],'conversation_id':conversation['id'],'consultation_status':turn['status'],'engine':turn['result']['engine'],'packaging_draft':'passed','jobs_created':0,'scope':'Real MCP stdio and local catalogue consultation; no model or analysis execution'}
                write_json(ROOT/'artifacts/advisor-mcp.json',report);print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':asyncio.run(main())

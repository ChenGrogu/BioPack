"""Perform an actual MCP initialize/list-tools exchange with the bundled Python."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params=StdioServerParameters(command=sys.executable,args=['-m','biopack.mcp_server'])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            identity=await session.initialize()
            result=await session.list_tools()
            names=[t.name for t in result.tools]
            assert 'research_tool_call' in names and 'research_projects' in names
            Path(sys.argv[1]).write_text(json.dumps({'status':'passed','server':identity.server_info.name,'tools':names},indent=2),encoding='utf-8')
asyncio.run(main())

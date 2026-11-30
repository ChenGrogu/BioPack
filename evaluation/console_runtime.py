"""Live service + MCP + actual containers. No mock scientific results."""
import asyncio
import json
import sys
import time
from pathlib import Path
from biopack.common import ROOT, write_json
from biopack.web.client import Client


def wait(client, key, timeout=300):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        job = client.call('GET', '/jobs/' + key)
        if job['status'] not in ('preparing', 'queued', 'running', 'cancelling'):
            return job
        time.sleep(1)
    raise TimeoutError(key)


async def mcp_check():
    from mcp.client import ClientSession
    from mcp.client.stdio import stdio_client, StdioServerParameters
    params = StdioServerParameters(command=sys.executable, args=['-m', 'biopack.mcp_server'], cwd=str(ROOT))
    with (ROOT / 'artifacts/console-mcp.stderr.log').open('w', encoding='utf-8') as log:
        async with stdio_client(params, errlog=log) as (read, write):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                tools = await session.list_tools()
                health = await session.call_tool('health', {})
                contracts = await session.call_tool('catalog_search', {'query': 'cell_annotation'})
                assert not health.is_error and not contracts.is_error
                assert len(tools.tools) == 16
                return {'status': 'passed', 'protocol': initialized.model_dump(mode='json', by_alias=True)['protocolVersion'], 'tools': [t.name for t in tools.tools], 'health': health.model_dump(mode='json'), 'catalog_result': contracts.model_dump(mode='json')}


def main():
    client = Client()
    evidence = {'scope': 'Local single-user UI/API and MCP integration; no new scientific fidelity claim', 'mcp': asyncio.run(mcp_check()), 'runs': []}
    for runtime in ('docker', 'apptainer', 'singularity'):
        job = client.call('POST', '/jobs', {'mode': 'run', 'tool_id': 'agglomerative_embedding_clustering', 'runtime': runtime, 'validation': 'builtin'})
        result = wait(client, job['id'])
        evidence['runs'].append({'job_id': job['id'], 'runtime': runtime, 'status': result['status'], 'result': result['summary'], 'scope': 'synthetic contract fixture; native SIF nested in Docker helpers for apptainer/singularity'})
        write_json(ROOT / 'artifacts/console-integration.json', evidence)
        assert result['status'] == 'passed', result
        print(runtime, result['status'], flush=True)
    cancelled = client.call('POST', '/jobs', {'mode': 'run', 'tool_id': 'pca_atac_tfidf_embedding'})
    client.call('POST', '/jobs/' + cancelled['id'] + '/cancel')
    cancelled = wait(client, cancelled['id'])
    assert cancelled['status'] == 'cancelled'
    evidence['cancellation'] = {'job_id': cancelled['id'], 'status': cancelled['status']}
    write_json(ROOT / 'artifacts/console-integration.json', evidence)
    print('MCP, three runtime paths, and cancellation passed', flush=True)


if __name__ == '__main__':
    main()

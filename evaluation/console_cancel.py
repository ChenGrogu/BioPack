"""Verify cancellation after an actual labelled runtime container starts."""
import subprocess
import time
from biopack.web.client import Client
from biopack.common import ROOT, write_json

c = Client()
for attempt in range(20):
    try:
        c.call('GET', '/health')
        break
    except Exception:
        if attempt == 19:
            raise
        time.sleep(.5)
job = c.call('POST', '/jobs', {'mode': 'run', 'tool_id': 'agglomerative_embedding_clustering', 'runtime': 'apptainer'})
key = job['id']
observed = []
for _ in range(100):
    result = subprocess.run(['docker', 'ps', '-q', '--filter', 'label=biopack.console.job=' + key], capture_output=True, text=True, timeout=10)
    observed = result.stdout.split()
    if observed:
        break
    time.sleep(.2)
assert observed, 'No running container was observed; do not count cancellation as passed'
c.call('POST', '/jobs/' + key + '/cancel')
for _ in range(60):
    record = c.call('GET', '/jobs/' + key)
    if record['status'] == 'cancelled':
        break
    time.sleep(.5)
remaining = subprocess.run(['docker', 'ps', '-aq', '--filter', 'label=biopack.console.job=' + key], capture_output=True, text=True, timeout=10).stdout.split()
assert record['status'] == 'cancelled' and not remaining
write_json(ROOT / 'artifacts/console-active-cancellation.json', {'status': 'passed', 'job_id': key, 'observed_running_containers': observed, 'remaining_containers': remaining, 'completion': record['summary']})
print('Actual running worker/container cancellation passed')

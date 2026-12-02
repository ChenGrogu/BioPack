"""Open the authenticated workbench of an already-running local service."""
import argparse,json,webbrowser,time
from pathlib import Path
from urllib.parse import quote
from biopack.web.client import Client

p=argparse.ArgumentParser();p.add_argument('--connection',default=str(Path.home()/'.biopack/connection.json'));p.add_argument('--wait',type=float,default=0)
args=p.parse_args();deadline=time.monotonic()+min(max(args.wait,0),60)
while True:
    try:
        client=Client(args.connection);client.call('GET','/projects');break
    except Exception:
        if time.monotonic()>=deadline:raise
        time.sleep(.5)
connection=json.loads(Path(args.connection).read_text(encoding='utf-8'))
webbrowser.open(client.url+'/workbench.html#token='+quote(connection['token'],safe=''))
print('Opened local project workbench; connection token not printed.')

"""Open the authenticated workbench of an already-running local service."""
import argparse,json,webbrowser
from pathlib import Path
from urllib.parse import quote
from biopack.web.client import Client

p=argparse.ArgumentParser();p.add_argument('--connection',default=str(Path.home()/'.biopack/connection.json'))
args=p.parse_args();client=Client(args.connection)
client.call('GET','/projects')
connection=json.loads(Path(args.connection).read_text(encoding='utf-8'))
webbrowser.open(client.url+'/workbench.html#token='+quote(connection['token'],safe=''))
print('Opened local project workbench; connection token not printed.')

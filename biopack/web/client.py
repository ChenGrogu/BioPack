"""Small shared client; never accepts a remote endpoint or puts secrets in URLs."""
import json
import os
from pathlib import Path
from urllib.parse import urlparse
import httpx


class Client:
    def __init__(self, connection_file=None):
        path = Path(connection_file or os.environ.get('BIOPACK_CONNECTION_FILE', Path.home() / '.biopack' / 'connection.json'))
        connection = json.loads(path.read_text(encoding='utf-8'))
        url = urlparse(connection['url'])
        if url.scheme != 'http' or url.hostname not in ('127.0.0.1', 'localhost', '::1') or url.username or url.password:
            raise ValueError('Only the local BioPack service is supported')
        self.url = connection['url'].rstrip('/')
        self.headers = {'Authorization': 'Bearer ' + connection['token']}

    def call(self, method, path, body=None, params=None):
        response = httpx.request(method, self.url + '/api' + path, json=body, params=params, headers=self.headers, timeout=30, trust_env=False)
        response.raise_for_status()
        return response.json()

    def upload(self, filename, project_id=None):
        path = Path(filename).resolve(strict=True)
        if not path.is_file() or path.stat().st_size > 512 * 1024 * 1024:
            raise ValueError('Choose a single file under 512 MiB')
        with path.open('rb') as file:
            if project_id:
                import re
                if not re.fullmatch('[0-9a-f]{32}',project_id):raise ValueError('Invalid project ID')
            endpoint='/api/projects/'+project_id+'/uploads' if project_id else '/api/uploads'
            response = httpx.post(self.url + endpoint, headers=self.headers, files={'file': (path.name, file)}, timeout=300, trust_env=False)
        response.raise_for_status()
        return response.json()

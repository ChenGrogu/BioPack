"""Isolated browser-test fixture: simulated API, never a real LLM result."""
import json,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import uvicorn
from biopack.web.app import create_app

KEY='fixture-browser-key-not-a-real-credential'
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        ok=self.path=='/v1/chat/completions' and self.headers.get('Authorization')=='Bearer '+KEY
        self.send_response(200 if ok else 401);self.send_header('Content-Type','application/json');self.end_headers()
        result={'model':'protocol-fixture-only','choices':[{'message':{'content':'{"status":"ok"}'},'finish_reason':'stop'}],'usage':{'prompt_tokens':20,'completion_tokens':5,'total_tokens':25}} if ok else {'error':'fixture authentication failure'}
        self.wfile.write(json.dumps(result).encode())

if __name__=='__main__':
    mock=ThreadingHTTPServer(('127.0.0.1',8767),Handler);threading.Thread(target=mock.serve_forever,daemon=True).start()
    root=Path(__file__).resolve().parents[1]
    app=create_app(root/'artifacts/model-ui-fixture',token='fixture-console-model-ui',start_worker=False)
    print('Isolated UI fixture: 8766; simulated model API: 8767',flush=True)
    try:uvicorn.run(app,host='127.0.0.1',port=8766,access_log=False,log_level='warning')
    finally:mock.shutdown();mock.server_close()

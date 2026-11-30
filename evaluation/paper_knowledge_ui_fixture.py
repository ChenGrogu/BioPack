"""Read-only UI acceptance fixture populated with REAL source extraction reports.
No model/build job is executed or reported as successful by this fixture.
"""
from pathlib import Path
import json,shutil
import uvicorn
from biopack.web.app import create_app
from biopack.common import write_json

if __name__=='__main__':
    base=Path('D:/BioPack/paper-knowledge-20261124')
    app=create_app(base/'ui-fixture',token='paper-knowledge-ui-test-only',start_worker=False)
    store=app.state.store
    if not store.list():
        for case in ('analysis','wet_dry'):
            record=store.create({'mode':'classify','goal':'页面验收：真实 PDF 提取证据回放（不执行模型或构建）','validation':'builtin'})
            output=store.root/'jobs'/record['id']/'output';(output/'sources').mkdir(parents=True)
            report=json.loads((base/f'{case}-trial-1/sources/sources.json').read_text(encoding='utf8'))
            write_json(output/'sources/sources.json',report)
            for link in report['method_knowledge']:write_json(output/'sources'/link['paper_source_id']/'method-knowledge.json',link)
            store.update(record['id'],'not_run',{'status':'not_run','success_scope':'UI fixture replays actual PDF extraction only; no model/build execution'})
    uvicorn.run(app,host='127.0.0.1',port=8768,log_level='warning')

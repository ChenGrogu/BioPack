from fastapi import File, UploadFile
from .schemas import Title,Material,Call,tool_catalog


def install(app, service, upload, artifact_map):
    from . import history
    records=service.records

    @app.get('/api/workbench/tools')
    def tools():return tool_catalog()

    @app.get('/api/projects')
    def projects():return records.projects()

    @app.get('/api/projects/overview')
    def overview():
        return history.overview(records)

    @app.get('/api/projects/{project}/builds/{key}')
    def build(project:str, key:str):
        return history.detail(service, project, key, artifact_map)

    @app.put('/api/projects/{project}')
    def rename(project:str, value:Title):
        return records.rename(project, value.title)

    @app.post('/api/projects',status_code=201)
    def create_project(value:Title):return records.create_project(value.title)

    @app.get('/api/projects/{project}/sessions')
    def sessions(project:str):return records.sessions(project)

    @app.post('/api/projects/{project}/sessions',status_code=201)
    def create_session(project:str,value:Title):return records.create_session(project,value.title)

    @app.post('/api/projects/{project}/uploads',status_code=201)
    async def project_upload(project:str,file:UploadFile=File(...)):
        records.project(project)
        result=await upload(file)
        records.own_upload(project,result['id'])
        return result

    @app.get('/api/projects/{project}/records')
    def list_records(project:str):return records.records(project)

    @app.post('/api/projects/{project}/materials',status_code=201)
    def material(project:str,value:Material):return service.material(project,value)

    @app.get('/api/projects/{project}/records/{key}/versions/{version}')
    def record(project:str,key:str,version:int):return records.record(project,{'id':key,'version':version})

    @app.get('/api/projects/{project}/sessions/{session}/context')
    def context(project:str,session:str):
        for call in records.calls(project,session):service.collect(project,call['id'])
        return service.context(project,session)

    @app.post('/api/projects/{project}/calls',status_code=202)
    def invoke(project:str,value:Call):return service.call(project,value)

    @app.get('/api/projects/{project}/calls')
    def calls(project:str,session:str|None=None):
        return [service.collect(project,c['id']) for c in records.calls(project,session)]

    @app.get('/api/projects/{project}/calls/{key}')
    def call(project:str,key:str):return service.collect(project,key)

    @app.get('/api/projects/{project}/jobs/{key}')
    def job(project:str,key:str):
        records.job(project,key)
        return service.details(key)

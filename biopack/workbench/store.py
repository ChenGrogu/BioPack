"""Additive tables in the existing job database, with immutable record revisions."""
import hashlib
import json
import time
import uuid
from biopack.common import require


def encoded(value):
    # TSV column order is part of a user interface definition. Persistence must
    # retain it; canonical hashing is deliberately separate from storage.
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def digest(value):
    canonical=json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode()).hexdigest()


def output_column_orders(args):
    """Order-sensitive portion of otherwise canonical tool arguments."""
    return [(d.get('contract_id'),list(d.get('output',{}).get('columns',{})))
            for d in args.get('interfaces',{}).get('contracts',[])]


class ProjectStore:
    def __init__(self, jobs):
        self.jobs = jobs
        with jobs.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS wb_projects(id TEXT PRIMARY KEY,title TEXT,created REAL);
                CREATE TABLE IF NOT EXISTS wb_sessions(id TEXT PRIMARY KEY,project_id TEXT,title TEXT,created REAL);
                CREATE TABLE IF NOT EXISTS wb_records(id TEXT,version INTEGER,project_id TEXT,kind TEXT,epistemic TEXT,title TEXT,body TEXT,refs TEXT,created REAL,PRIMARY KEY(id,version));
                CREATE INDEX IF NOT EXISTS wb_records_project ON wb_records(project_id,created);
                CREATE TABLE IF NOT EXISTS wb_uploads(upload_id TEXT PRIMARY KEY,project_id TEXT);
                CREATE TABLE IF NOT EXISTS wb_calls(id TEXT PRIMARY KEY,project_id TEXT,session_id TEXT,request_id TEXT,fingerprint TEXT,tool TEXT,args TEXT,status TEXT,job_id TEXT,result TEXT,created REAL,updated REAL,UNIQUE(project_id,session_id,request_id));
                CREATE TABLE IF NOT EXISTS wb_observations(job_id TEXT,fingerprint TEXT,record_id TEXT,PRIMARY KEY(job_id,fingerprint));
                CREATE TABLE IF NOT EXISTS wb_experiences(id TEXT PRIMARY KEY,project_id TEXT,job_id TEXT,conditions TEXT,evidence TEXT,created REAL,UNIQUE(project_id,job_id));
            ''')

    def project(self, key):
        with self.jobs.connect() as db:
            row = db.execute('SELECT * FROM wb_projects WHERE id=?', (key,)).fetchone()
        if row is None: raise KeyError(key)
        return dict(row)

    def projects(self):
        with self.jobs.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM wb_projects ORDER BY created DESC')]

    def rename(self, key, title):
        require(title.strip(), 'E_PROJECT_TITLE', '项目名不能为空。')
        with self.jobs.connect() as db:
            db.execute('UPDATE wb_projects SET title=? WHERE id=?', (title.strip(), key))
        return self.project(key)

    def create_project(self, title):
        key = uuid.uuid4().hex
        with self.jobs.connect() as db:
            db.execute('INSERT INTO wb_projects VALUES (?,?,?)', (key, title, time.time()))
        return self.project(key)

    def session(self, project, key):
        self.project(project)
        with self.jobs.connect() as db:
            row = db.execute('SELECT * FROM wb_sessions WHERE id=? AND project_id=?', (key, project)).fetchone()
        if row is None: raise KeyError(key)
        return dict(row)

    def sessions(self, project):
        self.project(project)
        with self.jobs.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM wb_sessions WHERE project_id=? ORDER BY created', (project,))]

    def create_session(self, project, title):
        self.project(project); key = uuid.uuid4().hex
        with self.jobs.connect() as db:
            db.execute('INSERT INTO wb_sessions VALUES (?,?,?,?)', (key, project, title, time.time()))
        return self.session(project, key)

    def record(self, project, ref):
        with self.jobs.connect() as db:
            row = db.execute('SELECT * FROM wb_records WHERE project_id=? AND id=? AND version=?',
                             (project, ref['id'], ref['version'])).fetchone()
        if row is None: raise KeyError(ref['id'])
        result = dict(row)
        result['body'] = json.loads(result['body']); result['refs'] = json.loads(result['refs'])
        return result

    def records(self, project):
        self.project(project)
        with self.jobs.connect() as db:
            refs = db.execute('SELECT id,MAX(version) AS version FROM wb_records WHERE project_id=? GROUP BY id ORDER BY MAX(created) DESC LIMIT 200', (project,)).fetchall()
        return [self.record(project, dict(r)) for r in refs]

    def add_record(self, project, kind, epistemic, title, body, refs=(), previous=None):
        self.project(project)
        for ref in refs: self.record(project, ref)
        if previous: self.record(project, previous)
        key = previous['id'] if previous else uuid.uuid4().hex
        with self.jobs.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT MAX(version) FROM wb_records WHERE id=?', (key,)).fetchone()
            version = row[0] or 0
            require(not previous or version == previous['version'], 'E_VERSION_CONFLICT', '记录已有新版本，请重新读取')
            db.execute('INSERT INTO wb_records VALUES (?,?,?,?,?,?,?,?,?)',
                       (key, version+1, project, kind, epistemic, title, encoded(body), encoded(list(refs)), time.time()))
        return self.record(project, {'id':key, 'version':version+1})

    def own_upload(self, project, key):
        self.project(project); self.jobs.upload(key)
        with self.jobs.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT project_id FROM wb_uploads WHERE upload_id=?', (key,)).fetchone()
            require(row is None or row[0] == project, 'E_PROJECT_SCOPE', '输入属于另一个项目')
            db.execute('INSERT OR IGNORE INTO wb_uploads VALUES (?,?)', (key, project))

    def check_upload(self, project, key):
        with self.jobs.connect() as db:
            row = db.execute('SELECT 1 FROM wb_uploads WHERE project_id=? AND upload_id=?', (project, key)).fetchone()
        require(row is not None, 'E_PROJECT_SCOPE', '输入未加入当前项目')

    def reserve(self, project, session, request_id, tool, args, long=False):
        self.session(project, session)
        fingerprint = digest({'tool':tool, 'args':args})
        with self.jobs.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT id,fingerprint FROM wb_calls WHERE project_id=? AND session_id=? AND request_id=?', (project, session, request_id)).fetchone()
            if row:
                require(row['fingerprint'] == fingerprint, 'E_IDEMPOTENCY_CONFLICT', '同一请求编号的内容发生改变；新尝试需新编号')
                previous=self.call(project, row['id'])
                require(output_column_orders(previous['args'])==output_column_orders(args),
                        'E_IDEMPOTENCY_CONFLICT','同一请求编号的输出列顺序发生改变；新尝试需新编号')
                return previous, False
            key = uuid.uuid4().hex; job = uuid.uuid4().hex if long else None; now = time.time()
            if job:
                db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', (job, now, now, 'preparing', encoded({'mode':'workbench_pending','project_id':project,'session_id':session,'call_id':key}), '{}'))
            db.execute('INSERT INTO wb_calls VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (key,project,session,request_id,fingerprint,tool,encoded(args),'submitted' if long else 'running',job,'{}',now,now))
        return self.call(project, key), True

    def call(self, project, key):
        with self.jobs.connect() as db:
            row = db.execute('SELECT * FROM wb_calls WHERE id=? AND project_id=?', (key, project)).fetchone()
        if row is None: raise KeyError(key)
        result = dict(row)
        result['args'] = json.loads(result['args']); result['result'] = json.loads(result['result'])
        if result['job_id']: result['job'] = self.jobs.get(result['job_id'])
        return result

    def calls(self, project, session=None):
        self.project(project)
        if session: self.session(project, session)
        with self.jobs.connect() as db:
            query='SELECT id FROM wb_calls WHERE project_id=?'; args=[project]
            if session: query+=' AND session_id=?'; args.append(session)
            rows=db.execute(query+' ORDER BY created DESC LIMIT 100',args).fetchall()
        return [self.call(project,r[0]) for r in rows]

    def finish(self, key, status, result):
        with self.jobs.connect() as db:
            db.execute('UPDATE wb_calls SET status=?,result=?,updated=? WHERE id=?', (status,encoded(result),time.time(),key))

    def job(self, project, job):
        with self.jobs.connect() as db:
            row=db.execute('SELECT 1 FROM wb_calls WHERE project_id=? AND job_id=?',(project,job)).fetchone()
        require(row is not None,'E_PROJECT_SCOPE','任务不属于当前项目')
        return self.jobs.get(job)

    def recover(self):
        # Only uncertain short dispatches are reconciled here. JobQueue owns jobs.
        with self.jobs.connect() as db:
            db.execute("UPDATE wb_calls SET status='interrupted',result=? WHERE status='running' AND job_id IS NULL",
                       (encoded({'code':'E_INTERRUPTED','message':'服务中断；未自动重复工具调用'}),))


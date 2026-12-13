"""Workspace-scoped public image downloads. A catalogue entry is not a method bundle."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from biopack import process
from biopack.market import pull


MIRRORS = ('dockerproxy.net', 'docker.1panel.live')


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    directory: str = Field(max_length=1024)
    prefix: str = Field(max_length=300)


def checked_directory(value):
    """Only a path on the selected host. Reject links, network paths and Windows devices."""
    path = Path(value)
    if (not path.is_absolute() or '..' in path.parts or path == Path(path.anchor)
            or value.startswith(('\\\\', '//')) or re.search(r'[\x00-\x1f]', value)
            or (os.name == 'nt' and any(re.search(r'[:*?"<>|]|[. ]$', p) or Path(p).is_reserved()
                                        for p in path.parts[1:]))):
        raise HTTPException(422, '请填写当前运行机器上的绝对目录，不能使用共享路径或父目录跳转。')
    try:
        if path.resolve() == path and (not path.exists() or path.is_dir()):
            return path
    except (OSError, RuntimeError, ValueError):
        pass
    raise HTTPException(422, '目录不可用，请检查权限并避开文件、链接和重定向目录。')


def prepare_directory(path):
    checked_directory(str(path))
    try:
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
        checked_directory(str(path))
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError:
        raise HTTPException(422, '无法创建或写入镜像目录，请检查路径和权限。') from None


def archive_path(directory, image):
    return directory / f"{image['repository'].split('/')[-1]}_{image['tag']}_{image['digest'][7:19]}.oci.tar"


class CorruptArchive(pull.PullError):
    pass


def docker_import(path, image, receipt):
    """Do not run the image, submit a mutable tag to a registry or replace another user's tag."""
    reference = image['repository'] + ':' + image['tag']

    def docker(args, timeout=30, stdin=None):
        result = process.run(['docker', *args], capture_output=True, timeout=timeout, stdin=stdin, text=True,
                             encoding='utf-8', errors='replace')
        if result.returncode:
            raise pull.PullError('Docker 不可用或导入失败，请检查当前机器的 Docker 服务和可用空间。')
        return result.stdout.strip()

    def matches():
        value = json.loads(docker(['image', 'inspect', reference]))[0]
        return (value.get('Id') == receipt['config_digest']
                or (value.get('Descriptor') or {}).get('digest') == receipt['manifest_digest'])

    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != receipt['sha256']:
            raise CorruptArchive('归档校验失败，已停止导入。请移走损坏的文件后重新下载。')
        if docker(['image', 'ls', '--quiet', '--no-trunc', reference]):
            if matches():
                return
            raise pull.PullError('Docker 中已有不同内容的同名标签，已保留原镜像。')
        # Use the same verified stream, even when WSL has no mount for this drive.
        stream.seek(0)
        docker(['image', 'load'], timeout=1800, stdin=stream)
    if not matches():
        raise pull.PullError('Docker 没有返回预期镜像，请检查引擎和镜像版本。')


class ImageMarket:
    def __init__(self, store, workspace):
        self.store = store
        self.default = str(Path(workspace).resolve() / 'images')
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='public-image')
        self.jobs = {}
        self.stop = {}
        self.images = {item['id']: item for item in json.loads(
            Path(pull.__file__).with_name('published.json').read_text(encoding='utf-8'))}
        with store.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS market_settings (id INTEGER PRIMARY KEY, directory TEXT, prefix TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS market_attempts (id TEXT PRIMARY KEY, created REAL, '
                       'directory TEXT, digest TEXT, action TEXT, status TEXT, details TEXT)')
            db.execute("UPDATE market_attempts SET status='interrupted' WHERE status='queued'")
            row = db.execute('SELECT directory, prefix FROM market_settings WHERE id=1').fetchone()
        self.settings = dict(row) if row else {'directory': self.default, 'prefix': ''}

    def busy(self):
        with self.lock:
            return bool(self.stop)

    def close(self):
        with self.lock:
            for signal in self.stop.values():
                signal.set()
        self.pool.shutdown(wait=True)

    def preferences(self):
        return {**self.settings, 'default_directory': self.default, 'mirrors': MIRRORS}

    def save(self, settings: Settings):
        try:
            prefix = pull.normalize_prefix(settings.prefix)
        except (ValueError, pull.PullError):
            raise HTTPException(422, '请输入 HTTPS 公共镜像站域名，可带端口或命名空间。请勿填写账号、密码、查询参数或私网地址。') from None
        directory = checked_directory(settings.directory or self.default)
        with self.lock:
            if self.stop:
                raise HTTPException(409, '下载或导入期间不能切换目录或来源。')
            prepare_directory(directory)
            with self.store.connect() as db:
                db.execute('INSERT OR REPLACE INTO market_settings VALUES (1,?,?)', (str(directory), prefix))
            self.settings = {'directory': str(directory), 'prefix': prefix}
            self.jobs.clear()
            return self.preferences()

    def receipts(self):
        with self.store.connect() as db:
            rows = db.execute("SELECT digest, details FROM market_attempts WHERE directory=? "
                              "AND status='downloaded' ORDER BY created", (self.settings['directory'],))
            return {row['digest']: json.loads(row['details']) for row in rows}

    def imported_images(self):
        """The workspace owns Docker imports even after its archive directory changes."""
        with self.store.connect() as db:
            timestamps = dict(db.execute(
                "SELECT digest, MAX(created) FROM market_attempts "
                "WHERE action='import' AND status='imported' GROUP BY digest"))
        return [{**item, 'imported_at': timestamps[item['digest']]}
                for item in self.images.values() if item['digest'] in timestamps]

    @staticmethod
    def available(path, receipt):
        try:
            return bool(receipt and path.is_file() and path.resolve() == path
                        and path.stat().st_size == receipt['bytes']
                        and path.stat().st_mtime_ns == receipt['mtime_ns'])
        except (OSError, RuntimeError):
            return False

    def snapshot(self):
        with self.lock:
            imported = [item['id'] for item in self.imported_images()]
            try:
                directory = checked_directory(self.settings['directory'])
            except HTTPException as exc:
                return {'settings': self.preferences(), 'jobs': {}, 'directory_error': exc.detail, 'imports': imported}
            receipts = self.receipts()
            result = {}
            for key, image in self.images.items():
                path = archive_path(directory, image)
                receipt = receipts.get(image['digest'])
                saved = self.available(path, receipt)
                job = self.jobs.get(key, {})
                if not saved and job.get('status') in ('downloaded', 'imported'):
                    job = {}
                if job or saved:
                    result[key] = {'status': 'downloaded', **job, 'saved': saved}
                    if saved:
                        result[key].update(path=str(path), bytes=receipt['bytes'], sha256=receipt['sha256'])
            return {'settings': self.preferences(), 'jobs': result, 'imports': imported}

    def start(self, key, action, settings):
        if key not in self.images:
            raise HTTPException(404, '未找到该发布镜像。')
        with self.lock:
            if settings.model_dump() != self.settings:
                raise HTTPException(409, '下载设置已更新，请刷新页面后再操作。')
            if key in self.stop:
                raise HTTPException(409, '该镜像已有任务在进行。')
            image = self.images[key]
            directory = checked_directory(self.settings['directory'])
            prepare_directory(directory)
            path = archive_path(directory, image)
            receipt = self.receipts().get(image['digest'])
            if action == 'download' and (path.exists() or path.is_symlink()):
                raise HTTPException(409, '目录已有同名文件，请核对并移走原文件，或更换下载目录。')
            if action == 'import' and not self.available(path, receipt):
                raise HTTPException(409, '本次下载记录与归档不符，请检查文件。')
            request_id = uuid.uuid4().hex
            prefix = self.settings['prefix']
            with self.store.connect() as db:
                db.execute('INSERT INTO market_attempts VALUES (?,?,?,?,?,?,?)',
                           (request_id, time.time(), str(directory), image['digest'], action,
                            'queued', json.dumps({'prefix': prefix})))
            self.jobs[key] = {'status': 'queued', 'action': action, 'received': 0, 'total': image['size_bytes']}
            signal = self.stop[key] = threading.Event()
            self.pool.submit(self.run, key, request_id, action, path, prefix, receipt, signal)
            return {'id': request_id, 'status': 'queued'}

    def run(self, key, request_id, action, path, prefix, receipt, signal):
        image = self.images[key]
        job = self.jobs[key]
        reserved = 0

        def progress(received, total):
            nonlocal reserved
            with self.lock:
                if signal.is_set():
                    raise InterruptedError
                job.update(status='downloading', received=received, total=total)
            if total and total > reserved:
                if shutil.disk_usage(path.parent).free < total - received + 32 * 1024**2:
                    raise pull.PullError('目标目录空间不足，请选择空间更大的磁盘。')
                reserved = total

        status, message = 'failed', ''
        details = {'prefix': prefix}
        try:
            if action == 'download':
                progress(0, image['size_bytes'])
                with tempfile.TemporaryDirectory(dir=path.parent, prefix='.biopack-') as temp:
                    partial = Path(temp) / 'image.part'
                    result = pull.download(image, prefix, partial, progress)
                    if partial.stat().st_size != result['bytes']:
                        raise pull.PullError('下载的归档大小不匹配。')
                    with self.lock:
                        if signal.is_set():
                            raise InterruptedError
                        checked_directory(str(path.parent))
                        # Publish only a complete verified file, exclusively, on the same volume.
                        if os.name == 'nt':
                            partial.rename(path)
                        else:
                            os.link(partial, path)
                        details.update(result, mtime_ns=path.stat().st_mtime_ns)
                        status = 'downloaded'
            else:
                with self.lock:
                    job.update(status='importing')
                docker_import(path, image, receipt)
                status = 'imported'
        except InterruptedError:
            status = 'cancelled'
        except CorruptArchive as exc:
            message = str(exc)
            details['corrupt'] = True
        except pull.PullError as exc:
            message = str(exc)
        except FileExistsError:
            message = '已有同名文件，已保留原文件。'
        except (OSError, process.SubprocessError):
            message = ('无法调用 Docker，请检查当前机器的引擎和权限。' if action == 'import'
                       else '写入镜像失败，请检查目标目录权限、可用空间和文件系统。')
        except Exception:
            message = '操作失败，请检查镜像源、归档和运行环境。'
        finally:
            with self.lock:
                if status == 'failed' and signal.is_set():
                    status, message = 'cancelled', ''
                try:
                    with self.store.connect() as db:
                        if details.get('corrupt'):
                            db.execute("UPDATE market_attempts SET status='corrupt' WHERE directory=? "
                                       "AND digest=? AND status='downloaded'",
                                       (str(path.parent), image['digest']))
                        db.execute('UPDATE market_attempts SET status=?, details=? WHERE id=?',
                                   (status, json.dumps({**details, 'message': message}), request_id))
                finally:
                    job.update(status=status, message=message)
                    self.stop.pop(key, None)

    def install(self, app):
        @app.get('/api/market')
        def catalogue():
            return {'images': list(self.images.values()), **self.snapshot()}

        app.get('/api/market/status')(self.snapshot)
        app.put('/api/market/settings')(self.save)

        @app.post('/api/market/{key}/download', status_code=202)
        def download(key: str, settings: Settings):
            return self.start(key, 'download', settings)

        @app.post('/api/market/{key}/import', status_code=202)
        def load(key: str, settings: Settings):
            return self.start(key, 'import', settings)

        @app.post('/api/market/{key}/cancel')
        def cancel(key: str):
            with self.lock:
                if key not in self.stop or self.jobs[key]['action'] != 'download':
                    raise HTTPException(409, '没有可取消的下载。')
                self.stop[key].set()
                self.jobs[key]['status'] = 'cancelling'
                return {'status': 'cancelling'}

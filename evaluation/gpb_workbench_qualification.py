"""Qualify a recorded workbench package without submitting duplicate analysis jobs.

The packaging step is driven by the real browser harness. This follow-up uses
the same project tools for second-input and SIF executions and actual downloads.
Frozen reference functions are imported only here, outside model generation.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import time
import traceback

import httpx

ACTIVE = {'preparing', 'queued', 'running', 'cancelling'}
HELPER = 'sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')


class Followup:
    def __init__(self, folder):
        self.folder = folder.resolve()
        self.frozen = read(folder / 'freeze.json')
        self.ui = read(folder / 'ui/report.json')
        self.connection = read(folder / 'connection.json')
        self.session = httpx.Client(trust_env=False)
        self.session.headers['Authorization'] = 'Bearer ' + self.connection['token']
        self.endpoint = '/api/projects/' + self.ui['project_id']
        self.out = folder / 'qualification'
        self.out.mkdir(exist_ok=True)
        self.job_root = folder / 'state/jobs' / self.ui['job_id']

    def api(self, method, endpoint, **kwargs):
        response = self.session.request(method, self.connection['url'] + endpoint,
                                        timeout=90, **kwargs)
        response.raise_for_status()
        return response.json()

    def call(self, key, tool, arguments):
        # Reissuing the identical request resumes its persistent call/job.
        payload = dict(session_id=self.ui['session_id'],
                       request_id='qualification-' + key,
                       tool=tool, arguments=arguments)
        result = self.api('POST', self.endpoint + '/calls', json=payload)
        write(self.out / ('call-' + key + '.json'), result)
        return result

    def terminal(self, call):
        while call.get('job') and call['job']['status'] in ACTIVE:
            time.sleep(3)
            call = self.api('GET', self.endpoint + '/calls/' + call['id'])
        return call

    def bundle(self):
        current = self.api('GET', self.endpoint + '/calls/' + self.ui['call_id'])
        assert current['job']['status'] in {'passed', 'partial'}, current['job']['status']
        bundles = list((self.job_root / 'output/methods').glob('*/bundle.json'))
        assert len(bundles) == 1, 'Expected exactly the selected route'
        original = bundles[0]
        bundle = read(original)
        state = read(self.job_root / 'output/state.json')
        selected = [c for c in state['capabilities'].values()
                    if c.get('bundle') == original.relative_to(self.job_root / 'output').as_posix()]
        assert len(selected) == 1 and selected[0]['status'] == 'passed'
        assert bundle['validation']['interface_and_execution'] == 'passed'
        recovery_selection = self.folder / 'delivery-selection.json'
        if recovery_selection.exists():
            selection = read(recovery_selection)
            recovery_path = Path(selection['recovery_receipt'])
            assert sha(recovery_path) == selection['sha256']
            recovery = read(recovery_path)
            assert recovery['status'] == 'passed'
            assert recovery['original_bundle_sha256'] == sha(original)
            recovered = Path(recovery['bundle'])
            assert sha(recovered) == recovery['bundle_sha256']
            newer = read(recovered)
            assert newer['image_id'] == bundle['image_id']
            assert newer['generation'] == bundle['generation']
            assert newer['interface_configuration'] == bundle['interface_configuration']
            return recovered, newer
        return original, bundle

    def compare(self, output, cohort, destination):
        data = next(x for x in self.frozen['inputs'] if x['cohort'] == cohort)
        for receipt in [data['request'], *data['data'], *data['reference_files']]:
            assert sha(receipt['path']) == receipt['sha256'], receipt['path']
        module_path = Path(self.frozen['source_directory']) / 'evaluation' / (
            'gpb_recent_paper_compare.py' if self.frozen['case'] == 'recent'
            else 'gpb_historical_paper_compare.py')
        spec = importlib.util.spec_from_file_location('frozen_comparator', module_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        started = time.time()
        record = dict(output=str(output), cohort=cohort, reference=data['reference_directory'],
                      comparator_sha256=sha(module_path), request_sha256=data['request']['sha256'],
                      started=started, status='running')
        try:
            record.update(module.compare(output, data['reference_directory'], data['request']['path']))
        except Exception as exc:
            record.update(status='failed', error=str(exc), traceback=traceback.format_exc())
        record['finished'] = time.time()
        record['elapsed_seconds'] = record['finished'] - started
        write(destination, record)
        return record

    def compare_package(self):
        destination = self.out / 'main-docker-comparison.json'
        if destination.exists():
            return read(destination)
        bundle_path, bundle = self.bundle()
        state = read(self.job_root / 'output/state.json')
        passed = [a for c in state['capabilities'].values() for a in c.get('attempts', [])
                  if a.get('image_id') == bundle['image_id'] and a.get('tests')]
        assert len(passed) == 1, 'Ambiguous generating attempt'
        tests = passed[0]['tests']
        assert len(tests) == 1 and tests[0]['status'] == 'passed'
        assert tests[0]['request_sha256'] == self.frozen['inputs'][0]['request']['sha256']
        output = self.job_root / 'output' / Path(passed[0]['context']).parent / 'test-0'
        record = self.compare(output, self.frozen['inputs'][0]['cohort'], destination)
        record.update(reuse_of_packaging_test=True, packaging_job_id=self.ui['job_id'],
                      image_id=bundle['image_id'], bundle_sha256=sha(bundle_path))
        write(destination, record)
        return record

    def material(self, kind, path, title):
        records = self.api('GET', self.endpoint + '/records')
        existing = [r for r in records if r['kind'] == kind and r['title'] == title]
        if existing:
            assert len(existing) == 1
            return {k: existing[0][k] for k in ('id', 'version')}
        with Path(path).open('rb') as stream:
            uploaded = self.api('POST', self.endpoint + '/uploads',
                                files={'file': (Path(path).name, stream)})
        record = self.api('POST', self.endpoint + '/materials', json=dict(
            kind=kind, title=title, upload_id=uploaded['id']))
        return {k: record[k] for k in ('id', 'version')}

    def run(self, cohort, runtime):
        name = cohort + '-' + runtime
        destination = self.out / (name + '.json')
        if destination.exists() and read(destination).get('status') not in ACTIVE | {'running'}:
            return read(destination)
        assert self.compare_package()['status'] == 'passed', 'Main original-method check must pass first'
        bundle_path, bundle = self.bundle()
        found = self.call('search-new-package', 'method_search', {'query': ''})['result']['bundles']
        selected = [r for r in found if r['image_id'] == bundle['image_id']
                    and r['contract_id'] == bundle['contract_id']]
        assert len(selected) == 1
        method = self.call('pin-new-package', 'method_select', {'entry_id': selected[0]['entry_id']})['result']
        data = next(x for x in self.frozen['inputs'] if x['cohort'] == cohort)
        for receipt in [data['request'], *data['data']]:
            assert sha(receipt['path']) == receipt['sha256']
        request_ref = self.material('request', data['request']['path'], cohort + ' / frozen request')
        data_refs = [self.material('input', x['path'], cohort + ' / ' + Path(x['path']).name) for x in data['data']]
        args = dict(method_ref={k: method[k] for k in ('id', 'version')},
                    request_refs=[request_ref], data_refs=data_refs, runtime=runtime,
                    previous_job_id=self.ui['job_id'])
        if runtime == 'singularity':
            from biopack import process
            probe = process.run(['docker', 'image', 'inspect', 'biopack/singularity-helper:4.6.0'],
                                capture_output=True, text=True, timeout=45)
            assert probe.returncode == 0 and json.loads(probe.stdout)[0]['Id'] == HELPER
        started = read(destination)['started'] if destination.exists() else time.time()
        call = self.call('run-' + name, 'method_run', args)
        record = dict(status='running', started=started, job_id=call['job_id'],
                      call_id=call['id'], request_sha256=data['request']['sha256'],
                      image_id=bundle['image_id'], bundle_sha256=sha(bundle_path),
                      runtime=runtime, cohort=cohort)
        write(destination, record)
        call = self.terminal(call)
        write(self.out / ('call-run-' + name + '.json'), call)
        record.update(status=call['job']['status'], finished=time.time(), summary=call['job'].get('summary'))
        record['wall_seconds'] = record['finished'] - started
        if record['status'] == 'passed':
            output = self.folder / 'state/jobs' / call['job_id'] / 'output'
            record['comparison'] = self.compare(output, cohort, self.out / (name + '-comparison.json'))
            if record['comparison']['status'] != 'passed':
                record['status'] = 'failed'
            record['output'] = str(output)
            write(self.out / (name + '-provenance.json'), read(output / 'provenance.json'))
        write(destination, record)
        return record

    def export(self):
        bundle_path, bundle = self.bundle()
        output = self.folder / 'exported-package'
        output.mkdir(exist_ok=True)
        export_job = self.ui['job_id']
        scope = 'result'
        if (self.folder / 'delivery-selection.json').exists():
            # A recovered registered bundle is exported via the actual analysis
            # job that pins it. The original packaging artifact list stays intact.
            analysis = read(self.out / 'additional-cohort-singularity.json')
            assert analysis['status'] == 'passed' and analysis['bundle_sha256'] == sha(bundle_path)
            export_job = analysis['job_id']
            scope = 'method'
        listing = self.call('list-package-files-' + scope, 'artifact_list', {'job_id': export_job})['result']
        prefix = bundle_path.parent.relative_to(self.job_root).as_posix() + '/' if scope == 'result' else ''
        files = [f for f in listing['artifacts' if scope == 'result' else 'method_artifacts'] if f['name'].startswith(prefix)]
        assert files and any(Path(f['name']).name == 'run.py' for f in files)
        receipts = []
        started = time.time()
        for item in files:
            relative = Path(item['name'][len(prefix):])
            target = (output / relative).resolve()
            assert target.is_relative_to(output.resolve())
            source = self.job_root / item['name'] if scope == 'result' else bundle_path.parent / item['name']
            expected = sha(source)
            if target.is_file():
                assert sha(target) == expected
                receipts.append(dict(path=relative.as_posix(), sha256=expected,
                                     bytes=target.stat().st_size, resumed=True))
                continue
            key = hashlib.sha256(item['name'].encode()).hexdigest()[:24]
            # Exporting a link is read-only; renew its short-lived ticket on resume.
            ticket_key = 'export-' + key + '-' + str(time.time_ns())
            ticket = self.call(ticket_key, 'result_export', dict(
                job_id=export_job, filename=item['name'], scope=scope))['result']
            # Signed URLs are transient credentials; never put them in release records.
            transient = self.out / ('call-' + ticket_key + '.json')
            transient.unlink()
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + '.partial')
            with self.session.stream('GET', self.connection['url'] + ticket['url'], timeout=90) as response:
                response.raise_for_status()
                with partial.open('wb') as stream:
                    for chunk in response.iter_bytes(4 * 1024 * 1024):
                        stream.write(chunk)
            assert sha(partial) == expected
            partial.replace(target)
            receipts.append(dict(path=relative.as_posix(), sha256=expected,
                                 bytes=target.stat().st_size, resumed=False))
        record = dict(status='passed', packaging_job_id=self.ui['job_id'], files=receipts,
                      export_job_id=export_job, export_scope=scope,
                      started=started, finished=time.time(), output=str(output),
                      scope='Actual authenticated workbench downloads, SHA256 matched to this new package')
        write(self.out / 'export.json', record)
        return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('attempt', type=Path)
    parser.add_argument('action', choices=['compare-package', 'run', 'export'])
    parser.add_argument('--cohort', choices=['full-input', 'additional-cohort'])
    parser.add_argument('--runtime', choices=['docker', 'singularity'])
    args = parser.parse_args()
    runner = Followup(args.attempt)
    if args.action == 'compare-package':
        result = runner.compare_package()
    elif args.action == 'run':
        assert args.cohort and args.runtime
        result = runner.run(args.cohort, args.runtime)
    else:
        result = runner.export()
    print(json.dumps({k: result.get(k) for k in ('status', 'job_id', 'cohort', 'runtime', 'output')}))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())

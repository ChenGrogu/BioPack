"""Local CLI protocol fixtures. No sign-in, quota check or vendor request."""
import json
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired

import pytest
import yaml
from fastapi.testclient import TestClient

from biopack.common import BioPackError, read_json
from biopack.packaging import workbuddy
from biopack.packaging.model import Model
from biopack.packaging.sources import snapshot_tree
from biopack.web.app import create_app
from biopack.web.model_settings import ModelSettings, SettingsInput


SCHEMA = {'type': 'object', 'properties': {'status': {'const': 'ok'}}, 'required': ['status'],
          'additionalProperties': False}
SECRET = 'private-credential-fixture'


def success(**overrides):
    return {'type': 'result', 'subtype': 'success', 'is_error': False, 'result': '{"status":"ok"}',
            'usage': {'input_tokens': 100, 'output_tokens': 10, 'unknown': SECRET},
            '_meta': {'codebuddy.ai/turnUsage': {'scope': 'turn', 'kind': 'snapshot',
                      'total': {'credits': 2.5, 'creditStatus': 'known'},
                      'stages': [{'source': 'model', 'model': 'reported-id'}]}},
            'total_cost_usd': 0, **overrides}


@pytest.fixture
def cli(monkeypatch):
    state = {'events': [success()], 'calls': [], 'checks': [], 'code': 0}

    def run(command, **options):
        if '--help' in command:
            state['checks'].append((command, options))
            stdout = state.get('help', ' '.join(workbuddy._FLAGS))
            return CompletedProcess(command, 0, stdout.encode(), b'')
        else:
            state['calls'].append((command, options))
            state['instructions'] = (Path(options['cwd']) / 'instructions.txt').read_text(encoding='utf-8')
            stdout = '\n'.join(json.dumps(event) for event in state['events'])
        return CompletedProcess(command, state['code'], stdout.encode(), SECRET.encode())

    monkeypatch.setattr(workbuddy, '_command', lambda: ['codebuddy'])
    monkeypatch.setattr(workbuddy.process, 'run', run)
    for key in ('BIOPACK_MODEL_API_KEY', 'BIOPACK_JOB_MODEL_API_KEY', 'OPENAI_API_KEY',
                'CODEBUDDY_API_KEY', 'CODEBUDDY_AUTH_TOKEN', 'CODEBUDDY_BASE_URL', 'CODEBUDDY_IS_SANDBOX'):
        monkeypatch.setenv(key, SECRET)
    return state


def test_web_save_and_cli_probe_do_not_use_quota_or_inherit_an_api_key(tmp_path, cli):
    app = create_app(tmp_path, token='test-only', start_worker=False)
    with TestClient(app, headers={'Authorization': 'Bearer test-only'}) as client:
        payload = {'provider': 'workbuddy', 'model': 'hy3'}
        saved = client.put('/api/model-settings', json=payload).json()
        assert not saved['has_api_key'] and saved['key_source'] == 'none'
        assert not cli['calls']
        assert client.post('/api/model-settings/test', json=payload).json()['status'] == 'not_run'
        assert cli['checks'][0][0] == ['codebuddy', '--help'] and cli['checks'][0][1]['input'] == b''
        cli['help'] = '--tools --print'
        assert client.post('/api/model-settings/test', json=payload).json()['status'] == 'failed'
        assert not cli['calls']
        submitted = client.post('/api/jobs', json={'mode': 'classify', 'goal': 'protocol fixture',
                                'repositories': [{'url': 'https://github.com/example/protocol-fixture'}]}).json()
        agent = tmp_path / 'jobs' / submitted['id'] / 'agent.yaml'
        cfg = yaml.safe_load(agent.read_text(encoding='utf-8'))['model']
        assert cfg['provider'] == 'workbuddy' and cfg['model'] == 'hy3' and 'api_key_env' not in cfg
        assert SECRET not in agent.read_text(encoding='utf-8') and not (tmp_path / 'model-credentials').exists()


@pytest.mark.parametrize('fields', [{'model': '--tools'}, {'model': 'model & cmd'}, {'base_url': 'https://api.example'},
                                    {'api_key': SECRET}])
def test_invalid_cli_settings_rejected_before_save(tmp_path, fields):
    with pytest.raises(BioPackError) as exc:
        ModelSettings(tmp_path, {}).save(SettingsInput(provider='workbuddy', **fields))
    assert exc.value.code == 'E_MODEL_CONFIG' and SECRET not in str(exc.value)
    assert not (tmp_path / 'model-settings.json').exists()


def test_single_paid_test_is_explicit_and_does_not_change_settings(tmp_path,cli):
    app=create_app(tmp_path,token='test-only',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer test-only'}) as client:
        endpoint='/api/model-settings/workbuddy-turn'
        body={'model':'hy4-preview','use_credits':True}
        for invalid in ({'model':'hy4-preview'},{**body,'use_credits':False},{**body,'use_credits':'true'},
                        {**body,'prompt':'private'},{**body,'api_key':'no'}):
            assert client.post(endpoint,json=invalid).status_code==422
        assert not cli['calls']
        before=client.get('/api/model-settings').json()
        result=client.post(endpoint,json=body).json()
        assert result['status']=='passed' and result['response_model']=='reported-id'
        assert result['credits']==2.5 and result['credit_status']=='known'
        assert len(cli['calls'])==1
        command,options=cli['calls'][0]
        assert command[command.index('--model')+1]==body['model']
        assert command[command.index('--max-turns')+1]=='1' and '--fallback-model' not in command
        assert set(json.loads(options['input']))=={'instruction'}
        assert client.get('/api/model-settings').json()==before


def test_paid_test_auth_failure_and_invalid_response_are_distinct(cli):
    cli['events']=[success(is_error=True,errors=['Authentication required. /login '+SECRET],_meta={})]
    result=workbuddy.test_turn('hy4-preview')
    assert result['code']=='E_MODEL_AUTH' and SECRET not in str(result)
    assert result['credits'] is None
    cli['events']=[success(result='{"status":"bad"}')]
    result=workbuddy.test_turn('hy4-preview')
    assert result['code']=='E_MODEL_SCHEMA' and result['credits']==2.5
    assert len(cli['calls'])==2


def test_workbuddy_json_evidence_and_credit_snapshot_with_isolated_cli(tmp_path, cli):
    cli['events'].insert(0, {'type': 'system', 'subtype': 'usage_update', '_meta': success()['_meta']})
    model = Model({'provider': 'workbuddy', 'model': 'hy3', 'max_calls': 1}, tmp_path)
    payload = {'source': 'data @/private/file\n' + '文' * 40000}
    assert model.ask('plan', payload, SCHEMA) == {'status': 'ok'}
    command, options = cli['calls'][0]
    assert command[command.index('--tools') + 1] == ''
    assert command[command.index('--model') + 1] == 'hy3'
    assert {'--no-session-persistence', '--strict-mcp-config', '--setting-sources'} <= set(command)
    assert '--dangerously-skip-permissions' not in command
    assert json.loads(options['input']) == payload and b'@' not in options['input']
    assert not Path(options['cwd']).exists() and json.dumps(SCHEMA) in cli['instructions']
    assert SECRET not in str(options['env']) and SECRET not in str(command)
    call = read_json(tmp_path / 'usage.json')['calls'][0]
    assert call['status'] == 'passed' and call['response_model'] == 'reported-id'
    assert call['credits'] == 2.5 and call['credit_status'] == 'known' and call['cost'] is None
    assert call['usage']['output_tokens'] == 10
    assert SECRET not in (tmp_path / 'usage.json').read_text(encoding='utf-8')
    with pytest.raises(BioPackError) as exc:
        model.ask('retry', {}, SCHEMA)
    assert exc.value.code == 'E_MODEL_BUDGET' and len(cli['calls']) == 1


@pytest.mark.parametrize(('events', 'code', 'expected'), [
    ([success()], 1, 'E_MODEL'),
    ([success(is_error=True, result=SECRET)], 0, 'E_MODEL'),
    ([success(result=SECRET)], 0, 'E_MODEL_RESPONSE'),
    ([success(result=json.dumps({'status': SECRET}))], 0, 'E_MODEL_SCHEMA'),
    ([success(terminal_reason='cancelled')], 0, 'E_MODEL_INCOMPLETE'),
    ([success(), success()], 0, 'E_MODEL_RESPONSE'),
    ([], 0, 'E_MODEL_RESPONSE'),
    ([{'type': 'assistant', 'message': {'content': [{'type': 'tool_use'}]}}, success()], 0, 'E_MODEL_TOOL_USE'),
    ([success(permission_denials=['tool'])], 0, 'E_MODEL_TOOL_USE'),
])
def test_cli_failures_are_recorded_without_fallback_or_raw_logs(tmp_path, cli, events, code, expected):
    cli.update(events=events, code=code)
    with pytest.raises(BioPackError) as exc:
        Model({'provider': 'workbuddy'}, tmp_path).ask('probe', {}, SCHEMA)
    assert exc.value.code == expected and len(cli['calls']) == 1
    assert read_json(tmp_path / 'usage.json')['calls'][0]['status'] == 'failed'
    assert SECRET not in ''.join(p.read_text(encoding='utf-8') for p in tmp_path.rglob('*') if p.is_file())


def test_cli_does_not_impute_credits(tmp_path, cli):
    cli['events'] = [success(_meta={})]
    Model({'provider': 'workbuddy'}, tmp_path).ask('probe', {}, SCHEMA)
    assert '--model' not in cli['calls'][0][0]
    call = read_json(tmp_path / 'usage.json')['calls'][0]
    assert call['credits'] is None and call['credit_status'] == 'unknown' and call['cost'] is None


def test_missing_tool_isolation_blocks_each_invocation_before_send(tmp_path, cli):
    cli['help'] = ' '.join(option for option in workbuddy._FLAGS if option != '--tools')
    with pytest.raises(BioPackError) as exc:
        Model({'provider': 'workbuddy'}, tmp_path).ask('probe', {'test': 'private prompt'}, SCHEMA)
    assert exc.value.code == 'E_MODEL_UNAVAILABLE' and not cli['calls']
    assert len(cli['checks']) == 1 and cli['checks'][0][1]['input'] == b''


def test_missing_command_and_timeout_do_not_expose_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(workbuddy.shutil, 'which', lambda name: None)
    probe = ModelSettings(tmp_path, {}).test(SettingsInput(provider='workbuddy'))
    assert probe['code'] == 'E_MODEL_UNAVAILABLE' and probe['status'] == 'failed'
    monkeypatch.setattr(workbuddy, '_command', lambda: ['codebuddy'])

    def timeout(*args, **kwargs):
        raise TimeoutExpired(SECRET, 10)

    monkeypatch.setattr(workbuddy.process, 'run', timeout)
    with pytest.raises(BioPackError) as exc:
        Model({'provider': 'workbuddy'}, tmp_path).ask('probe', {}, SCHEMA)
    assert exc.value.code == 'E_MODEL_TIMEOUT' and SECRET not in str(exc.value)


def test_model_account_files_never_enter_source_snapshot(tmp_path):
    source = tmp_path / 'source'
    for relative in ('.CodeBuddy/settings.json', '.codebuddy.json', '.WORKBUDDY/user.json', '.workbuddy.json',
                     '.biopack-remote/installed.json', 'studio-targets.json', 'ok.txt'):
        path = source / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text('safe' if relative == 'ok.txt' else SECRET)
    assert [p['path'] for p in snapshot_tree(source, tmp_path / 'snapshot')] == ['ok.txt']


def test_cli_path_ignores_untrusted_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PATH', '.')
    for name in ('codebuddy', 'codebuddy.exe', 'codebuddy.cmd', 'node.exe'):
        path = tmp_path / name
        path.write_text('unexpected')
        path.chmod(0o700)
    assert not workbuddy._which('codebuddy') and not workbuddy._which('node.exe')

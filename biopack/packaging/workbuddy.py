"""One headless WorkBuddy Code turn using the controller account's CLI login."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

from biopack import process
from biopack.common import BioPackError, require


_FLAGS = ('--print', '--output-format', '--verbose', '--tools', '--strict-mcp-config',
          '--no-session-persistence', '--setting-sources', '--system-prompt-file',
          '--max-turns', '--model')
_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,159}')
_FAILED = 'WorkBuddy 调用失败。请在运行 BioPack 的主机确认 codebuddy 已登录、套餐支持 CLI、模型可用且积分充足。'


def validate_config(config):
    require(not any(config.get(k) for k in ('base_url', 'api_key', 'api_key_env', 'command')),
            'E_MODEL_CONFIG', 'WorkBuddy 使用 codebuddy 的登录状态，请移除 API 地址、密钥和自定义命令')
    name = config.get('model') or ''
    require(isinstance(name, str) and (not name or _MODEL.fullmatch(name)), 'E_MODEL_CONFIG',
            '请填写 WorkBuddy Code CLI 中的模型 ID，或留空使用默认模型')
    return name


def _which(name):
    # Python 3.11 on Windows normally searches the working directory first.
    # A source or task directory must not supply the account's CLI or Node.
    for directory in os.get_exec_path():
        if Path(directory).is_absolute():
            executable = shutil.which(str(Path(directory) / name))
            if executable:
                return executable
    return None


def _command():
    executable = _which('codebuddy')
    require(executable, 'E_MODEL_UNAVAILABLE',
            '当前主机未找到 codebuddy。请安装 WorkBuddy Code CLI，用订阅账号登录后重启 BioPack。')
    path = Path(executable).absolute()
    if os.name != 'nt' or path.suffix.lower() == '.exe':
        return [str(path)]
    # Avoid cmd.exe shims. Launch the npm entry point with Node directly so
    # empty arguments survive on Windows and a timeout kills the CLI itself.
    node = _which('node.exe')
    for base in (path.parent / 'node_modules', path.parent.parent):
        entry = base / '@tencent-ai' / 'codebuddy-code' / 'bin' / 'codebuddy'
        if node and entry.is_file():
            return [node, str(entry)]
    raise BioPackError('E_MODEL_UNAVAILABLE', '请安装官方 codebuddy.exe 或使用 npm 安装 @tencent-ai/codebuddy-code 和 Node.js')


def _run(command, directory, data, timeout):
    # Do not forward a controller key, another provider's key, an endpoint
    # override or a setting that bypasses the CLI permission checks.
    keep = {'PATH', 'PATHEXT', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'APPDATA', 'LOCALAPPDATA',
            'HOME', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH', 'TEMP', 'TMP', 'TMPDIR',
            'USER', 'USERNAME', 'LANG', 'LC_ALL', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME',
            'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'NODE_EXTRA_CA_CERTS', 'SSL_CERT_FILE'}
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    env.update(CODEBUDDY_CODE_DISABLE_BACKGROUND_TASKS='1', CODEBUDDY_CODE_DISABLE_AUTO_MEMORY='1',
               CODEBUDDY_API_KEY_DISABLED='1', NO_COLOR='1')
    try:
        return process.run(command, input=data, cwd=directory, env=env, timeout=timeout,
                           stdout=process.PIPE, stderr=process.DEVNULL,
                           creationflags=getattr(process, 'CREATE_NO_WINDOW', 0))
    except process.TimeoutExpired:
        raise BioPackError('E_MODEL_TIMEOUT', f'WorkBuddy 等待超时（{timeout} 秒），未自动重试。') from None
    except OSError:
        raise BioPackError('E_MODEL_UNAVAILABLE', '无法启动 WorkBuddy Code CLI，请检查安装和执行权限。') from None


def probe():
    """Check installed flags only. Never make a model request while probing."""
    command = _command()
    with tempfile.TemporaryDirectory(prefix='biopack-cli-') as directory:
        check = _run([*command, '--help'], directory, b'', 15)
    options = set(re.findall(r'--[a-zA-Z-]+', check.stdout.decode('utf-8', errors='replace')))
    require(check.returncode == 0 and options.issuperset(_FLAGS), 'E_MODEL_UNAVAILABLE',
            '当前 codebuddy 未提供所需的非交互或安全选项，请更新官方 WorkBuddy Code CLI。')
    return command


def _usage(event, record):
    usage = event.get('usage')
    if isinstance(usage, dict):
        fields = ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')
        record['usage'] = {k: usage[k] for k in fields if type(usage.get(k)) is int and usage[k] >= 0} or None
    # The last result repeats the whole turn. Never add deltas or interpret
    # total_cost_usd (which can be zero) as credits or a confirmed cost.
    meta = event.get('_meta')
    turn = meta.get('codebuddy.ai/turnUsage') if isinstance(meta, dict) else None
    if not isinstance(turn, dict) or turn.get('kind') != 'snapshot' or turn.get('scope') != 'turn':
        return
    total = turn.get('total')
    if isinstance(total, dict) and total.get('creditStatus') in ('known', 'partial'):
        value = total.get('credits')
        if type(value) in (int, float) and value >= 0 and math.isfinite(value):
            record.update(credits=value, credit_status=total['creditStatus'])
    for stage in turn.get('stages') or []:
        if isinstance(stage, dict) and stage.get('source') == 'model':
            name = stage.get('model')
            if isinstance(name, str) and _MODEL.fullmatch(name):
                record['response_model'] = name


def _result(completed, record):
    failure = 'WorkBuddy 未返回有效的单轮 JSON 结果。'
    require(len(completed.stdout) <= 16 * 1024 * 1024, 'E_MODEL_RESPONSE', 'WorkBuddy 响应超过 16 MiB')
    final = None
    tool_use = False
    try:
        for line in completed.stdout.decode('utf-8').split('\n'):
            if not line.strip():
                continue
            event = json.loads(line)
            require(isinstance(event, dict), 'E_MODEL_RESPONSE', failure)
            if event.get('type') == 'result':
                require(final is None, 'E_MODEL_RESPONSE', failure)
                final = event
                _usage(event, record)
            if event.get('type') in ('tool_use', 'tool_result', 'tool_progress') or event.get('parent_tool_use_id'):
                tool_use = True
            if event.get('type') in ('assistant', 'user'):
                message = event['message']
                blocks = message.get('content', [])
                if message.get('tool_calls') or message.get('stop_reason') == 'tool_use' or any(
                    isinstance(b, dict) and b.get('type') in ('tool_use', 'server_tool_use', 'tool_result') for b in blocks
                ):
                    tool_use = True
        require(not tool_use and not (final and final.get('permission_denials')), 'E_MODEL_TOOL_USE',
                'WorkBuddy 尝试调用工具，已拒绝本次结果。')
        if final and final.get('is_error') and re.search(
                r'authentication required|not logged in|/login\b|请先登录',
                json.dumps([final.get('errors'),final.get('result')], ensure_ascii=False),re.I):
            raise BioPackError('E_MODEL_AUTH', '请在运行 BioPack 的机器上打开 codebuddy，输入 /login，用 WorkBuddy 同一账号登录。')
        require(completed.returncode == 0, 'E_MODEL', _FAILED)
        require(final is not None, 'E_MODEL_RESPONSE', failure)
        require(final.get('subtype') == 'success' and final.get('is_error') is False, 'E_MODEL', _FAILED)
        require(not final.get('terminal_reason') and final.get('num_turns', 1) == 1,
                'E_MODEL_INCOMPLETE', 'WorkBuddy 没有正常完成单轮请求。')
        require(isinstance(final.get('result'), str), 'E_MODEL_RESPONSE', failure)
        return json.loads(final['result'])
    except (ValueError, KeyError, AttributeError, TypeError, OverflowError):
        if completed.returncode:
            raise BioPackError('E_MODEL', _FAILED) from None
        raise BioPackError('E_MODEL_RESPONSE', failure) from None


def completion(config, system, payload, schema, record):
    name = validate_config(config)
    record.update(credits=None, credit_status='unknown')
    # The CLI can expand @file references in plain text. Keep untrusted input
    # as JSON data and avoid command-line length limits, including on Windows.
    data = json.dumps(payload, ensure_ascii=False).replace('@', r'\u0040').encode('utf-8')
    command = [*probe(), '--print', '--output-format', 'stream-json', '--verbose',
               '--tools', '', '--strict-mcp-config', '--setting-sources', 'project',
               '--no-session-persistence', '--max-turns', '1',
               '--system-prompt-file', 'instructions.txt']
    if name:
        command.extend(['--model', name])
    with tempfile.TemporaryDirectory(prefix='biopack-model-') as directory:
        instructions = system + '\nReturn only valid JSON matching this JSON Schema:\n' + json.dumps(schema)
        (Path(directory) / 'instructions.txt').write_text(instructions, encoding='utf-8')
        completed = _run(command, directory, data, config.get('timeout_seconds', 420))
    return _result(completed, record)


def test_turn(model):
    """One explicitly requested, potentially billable turn. No workspace inputs."""
    name = model.strip()
    record = {}
    schema = {'type':'object','properties':{'status':{'const':'ok'}},
              'required':['status'],'additionalProperties':False}
    try:
        result = completion({'provider':'workbuddy','model':name,'timeout_seconds':100},
                            'This is a connection test. Return exactly {"status":"ok"} as a JSON object, without Markdown.',
                            {'instruction':'Return {"status":"ok"}.'}, schema, record)
        require(result == {'status':'ok'}, 'E_MODEL_SCHEMA', '模型回复未通过 JSON 校验。')
        record.update(status='passed',message='单次请求和 JSON 校验通过。')
    except BioPackError as exc:
        record.update(status='failed',code=exc.code,message=str(exc))
    return record

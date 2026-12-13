"""OpenAI-compatible JSON calls shared by the agent and its connection probe."""
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from jsonschema import Draft202012Validator
from biopack.common import BioPackError, require


def base_url(value):
    value = value.strip().rstrip('/')
    require(not any(ord(c)<32 for c in value), 'E_MODEL_CONFIG', 'Base URL 包含非法控制字符')
    parsed = urllib.parse.urlsplit(value)
    require(parsed.hostname and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment,
            'E_MODEL_CONFIG', 'Base URL 必须是无账号、查询参数或片段的服务地址')
    require(parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost', '::1')),
            'E_MODEL_CONFIG', '远程 API 必须使用 HTTPS；本机 localhost / 127.0.0.1 可使用 HTTP')
    require(not parsed.path.endswith('/chat/completions'), 'E_MODEL_CONFIG', '请填写 Base URL，例如 https://服务地址/v1，不要包含 /chat/completions')
    try: parsed.port
    except ValueError: raise BioPackError('E_MODEL_CONFIG', 'API 端口格式不正确') from None
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise BioPackError('E_MODEL_REDIRECT', '模型服务发生重定向，请直接填写最终 API 地址；密钥未转发到新地址')


def deepseek_api(config):
    return (config.get('provider','openai_compatible') == 'openai_compatible'
            and config.get('base_url','').strip().rstrip('/') in ('https://api.deepseek.com', 'https://api.deepseek.com/v1')
            )


def deepseek_flash(config):
    return deepseek_api(config) and config.get('model') in ('deepseek-flash', 'deepseek-v4-flash')


def shape(schema):
    """A compact structural hint, never used to supply a response or its defaults."""
    if 'properties' in schema:
        return {k:shape(v) for k,v in schema['properties'].items()}
    if 'items' in schema:
        return [shape(schema['items'])]
    if 'enum' in schema:
        return '<one of: '+', '.join(map(str,schema['enum']))+'>'
    return '<'+str(schema.get('type','value'))+'>'


def completion(config, key, system, payload, schema, *, probe=False):
    base = base_url(config['base_url'])
    require(bool(config.get('model', '').strip()), 'E_MODEL_CONFIG', '请填写 Model Name')
    local = urllib.parse.urlsplit(base).hostname in ('127.0.0.1', 'localhost', '::1')
    require(key or local, 'E_MODEL_UNAVAILABLE', '请配置该服务的 API Key')
    mode = config.get('response_mode', 'json_schema')
    require(mode in ('json_schema', 'json_object', 'text_json'), 'E_MODEL_CONFIG', '未知 JSON 输出模式')
    body = {'model': config['model'], 'stream': False, 'messages': [
        {'role': 'system', 'content': system + '\nReturn a JSON object matching this JSON Schema exactly:\n' + json.dumps(schema)},
        {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]}
    # Keep the structured response budget available for JSON on DeepSeek Flash.
    # Do not send provider-specific parameters to compatible gateways.
    if deepseek_flash(config):
        body['thinking'] = {'type': 'disabled'}
        body['messages'][0]['content'] += (
            '\nReturn ONE valid JSON object, never the schema. Escape literal newlines and quotes in strings. '
            'Use empty arrays where no items apply. No markdown, comments, or invented fields. '
            'Structure guide (replace all placeholders with real values of the indicated types): '
            + json.dumps(shape(schema), ensure_ascii=False, separators=(',', ':')))
    if mode == 'json_schema': body['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'packaging_response', 'strict': True, 'schema': schema}}
    elif mode == 'json_object': body['response_format'] = {'type': 'json_object'}
    if config.get('max_output_tokens'):
        require(config.get('token_limit_field','max_tokens') in ('max_tokens','max_completion_tokens'), 'E_MODEL_CONFIG', '未知 token 限制参数')
        body[config.get('token_limit_field', 'max_tokens')] = config['max_output_tokens']
    headers = {'Content-Type': 'application/json'}
    if key: headers['Authorization'] = 'Bearer ' + key
    req = urllib.request.Request(base + '/chat/completions', data=json.dumps(body).encode(), headers=headers)
    timeout = min(config.get('timeout_seconds', 420), 30) if probe else config.get('timeout_seconds', 420)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            raw = response.read(8 * 1024 * 1024 + 1)
            require(len(raw) <= 8 * 1024 * 1024, 'E_MODEL_RESPONSE', '模型响应超过 8 MiB 限制')
            data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        errors = {401: ('E_MODEL_AUTH', 'API Key 无效或已过期'), 403: ('E_MODEL_AUTH', '该密钥或地区无权访问所选模型'),
                  404: ('E_MODEL_ENDPOINT', '未找到 API 路径或模型，请检查 Base URL 和 Model Name'),
                  429: ('E_MODEL_RATE_LIMIT', '服务限流或额度不足，请检查配额后重试'),
                  400: ('E_MODEL_REQUEST', '服务拒绝请求，请检查模型和 JSON / token 限制模式')}
        code, message = errors.get(exc.code, ('E_MODEL_REMOTE', '模型服务返回 HTTP ' + str(exc.code)))
        raise BioPackError(code, message) from None
    except (TimeoutError, socket.timeout): raise BioPackError('E_MODEL_TIMEOUT', '模型服务连接或响应超时') from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason,(socket.timeout,TimeoutError)):raise BioPackError('E_MODEL_TIMEOUT', '模型服务连接或响应超时') from None
        raise BioPackError('E_MODEL_NETWORK', '无法连接模型服务，请检查地址、网络与 TLS 证书') from None
    except (ValueError, UnicodeError): raise BioPackError('E_MODEL_RESPONSE', '模型服务返回的不是合法 JSON 响应') from None
    try:
        choice = data['choices'][0]
        require(not choice['message'].get('tool_calls'), 'E_MODEL_TOOL_USE', '规划接口只接受 JSON，不执行模型返回的工具调用')
        if choice.get('finish_reason') in ('length', 'content_filter'):
            raise BioPackError('E_MODEL_INCOMPLETE', '模型输出达到长度上限' if choice['finish_reason']=='length' else '模型输出被服务商过滤')
        content = choice['message']['content']
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise BioPackError('E_MODEL_RESPONSE', f'模型返回的 JSON 无效，第 {exc.lineno} 行第 {exc.colno} 列') from None
        errors = list(Draft202012Validator(schema).iter_errors(result))
        if errors:
            issues = []
            for err in errors[:8]:
                path = '$'+''.join(f'[{k}]' if isinstance(k,int) else '.'+k for k in err.absolute_path)
                detail = err.validator
                if err.validator == 'required':
                    detail += ' ' + ','.join(k for k in err.validator_value if k not in err.instance)
                if err.validator == 'type':
                    detail += ' ' + str(err.validator_value)
                issues.append(path+' '+detail)
            raise BioPackError('E_MODEL_SCHEMA','模型输出字段校验失败（JSON schema）：'+' | '.join(dict.fromkeys(issues)))
    except (KeyError, IndexError, TypeError, ValueError):
        raise BioPackError('E_MODEL_RESPONSE', '响应缺少合法的 choices[0].message.content JSON') from None
    return result, data.get('usage'), data.get('model', config['model'])

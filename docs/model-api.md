# 大模型 API 设置

在网页左侧点击“大模型 API”，或打开 `http://127.0.0.1:8765/#model`。布局参考了与用户所给网站对应的 [JiekaiLab/GEOAgent 配置源码](https://github.com/JiekaiLab/GEOAgent/blob/master/app.py)：服务商预设、API Key、Base URL 和 Model Name。本轮读取了官方源码；动态站点在检查时加载超时，没有声称逐像素复刻页面。

1. 连接方式选择“大模型 API · OpenAI 兼容协议”。
2. 选择服务商预设，或手动填写 Base URL。基础地址不要包含 `/chat/completions`。
3. 填写自己账户可用的 Model Name 和 API Key。模型 ID 可自由填写，预设不承诺某个模型对你的账户可用。
4. 点击“保存并用于新任务”，然后“测试 API 连接”。测试只发送一条最小 JSON 请求，不发送论文、仓库或数据文件；使用所设置的输出 token 上限，最长等待 30 秒。
5. 返回“封装新方法”提交来源。新任务使用提交时的模型与预算快照，之后更换配置不影响已排队任务。

保留 Codex CLI 模式；现有默认配置不会因为打开设置页面而改变。已有镜像的分析运行仍然不依赖大模型。

## 兼容范围

实现 OpenAI Chat Completions 协议（`POST {base_url}/chat/completions`）。预设提供 DeepSeek、通义千问、Kimi、智谱、OpenAI、OpenRouter 和本机服务地址；允许自定义。预设只是可编辑地址，不代表各供应商及其所有模型已实际验收。原生 Anthropic Messages、Gemini 原生协议、Responses API 本轮没有单独实现，可以使用提供 Chat Completions 的兼容网关。

默认使用 JSON Object。服务支持时可选严格 JSON Schema；不支持格式参数时可选“提示词 JSON”。三种模式均在本地执行相同 schema 校验，不会接受不符合结构的回复，也不会默默切换供应商或模式。[DeepSeek 官方 JSON 文档](https://api-docs.deepseek.com/guides/json_mode/)说明了 JSON Object 参数及截断处理，本项目同样拒绝截断/非 JSON 输出。

调用次数、单次超时、最大输出 token 和 token 参数名可在高级设置修改。部分模型使用 `max_completion_tokens`，其他兼容服务使用 `max_tokens`；不支持时明确报错。记录模型返回的 token 用量；没有报价数据时成本为 null，不预估为零。连接成功只说明该模型完成了一次 JSON 请求，不代表源码分类、构建或科学结果已经通过。

## 密钥与任务记录

网页输入密钥后由本机控制端保存，读取配置的接口只返回是否已配置，不返回密钥。Windows 使用当前用户 DPAPI 加密；其他平台使用权限为 0600 的本机文件，目录权限 0700，不声称加密。不会把密钥放入浏览器存储、任务 YAML、提示词、镜像构建目录或下载包。

每份凭据绑定准确的 Base URL。切换地址后必须提供该服务的密钥，不能把原服务的密钥发送给另一个地址。HTTP 重定向不会转发密钥。远程地址必须 HTTPS，本机 localhost / 127.0.0.1 / ::1 可用 HTTP；本机不要求认证的服务允许空密钥。

模型设置位于工作区状态目录的 `model-settings.json`；凭据单独保存在 `model-credentials/`。每个任务仅记录非秘密配置和凭据引用，旧引用保留以供排队任务使用。不要将整个控制端状态目录当作分析镜像交付；网页交付下载不会暴露该目录。

## 本地配置接口

以下接口继承本地令牌 / 浏览器会话认证和跨站检查：

| 接口 | 用途 |
|---|---|
| `GET /api/model-settings` | 返回已保存的公开配置和预设，不含密钥 |
| `PUT /api/model-settings` | 保存设置；可选 `api_key` 字段用于更新密钥 |
| `POST /api/model-settings/test` | 测试提交的设置，不自动保存新密钥或切换默认模型 |

示例请求（示例值不是真实凭据）：

```json
{
  "provider": "openai_compatible",
  "preset": "custom",
  "base_url": "https://your-provider.example/v1",
  "model": "your-model-id",
  "api_key": "ENTER_YOUR_OWN_KEY",
  "response_mode": "json_object",
  "max_calls": 8,
  "timeout_seconds": 420,
  "max_output_tokens": 8192,
  "token_limit_field": "max_tokens"
}
```

直接使用 CLI 时可沿用 `api_key_env`，见 `agent.api.config.example.yaml`。网页提交的任务由 worker 读取已绑定的凭据，再通过仅存在于该工作进程的环境变量交给模型调用器。

## 本轮验证

实际执行了本机 HTTP 测试服务、三种 JSON 模式、401/403/404/429/400/502、重定向拒绝、错误结构和截断拒绝、凭据保存/重读、队列配置快照及 worker 凭据传递。浏览器验证了预设填写、保存、测试、错误提示、刷新与移动布局。测试服务是明确标注的协议 fixture，不是真实大模型。

尚未提供真实供应商 API Key，因此真实供应商调用和 API 驱动的完整封装验收为 not_run；没有复用或读取其他应用的密钥。现有 Codex 模式的历史运行证据仍保留。

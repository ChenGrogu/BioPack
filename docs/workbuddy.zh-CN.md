# 使用 WorkBuddy 订阅账号

腾讯的[个人版订阅说明](https://www.codebuddy.cn/docs/ide/Account/pricing)确认，WorkBuddy 和 WorkBuddy Code 共用同一账号的积分。请在[套餐对照表](https://www.codebuddy.cn/pricing/)确认账号具有 CLI 使用权限。BioPack 通过官方 WorkBuddy Code CLI（命令名 `codebuddy`）调用模型，实际扣减以腾讯的[套餐与用量](https://www.codebuddy.cn/docs/ide/Account/usage)为准。

## 只有桌面客户端登录时

桌面客户端可以直接用账号积分。BioPack Web R10.2 的自动调用使用 WorkBuddy Code CLI，需要独立登录。请先看[腾讯的套餐对照表](https://www.workbuddy.cn/docs/workbuddy/Pricing)中的「CLI 访问支持」。体验版可以有可用积分，当前套餐表没有列出该版本的 CLI 权益。遇到要求登录的提示时，不能据此判断积分已耗尽。

在客户端新建任务并选择 Hy4，可以用下方消息单独检查回复。每次发送都可能消耗积分，测试不需要上传文件。

> BioPack 连接测试。不要调用工具、读写文件或联网。只回复一个 JSON 对象，唯一字段 status 的值为小写字符串 ok。不要代码块和其他说明。

2026 年 12 月 13 日，Windows 客户端实测返回 `{"status":"ok"}`，回复通过 R10.2 单次测试的字段校验。账户余额变化与会话消耗一致。此检查只验证了客户端。R10.2 没有接入[腾讯的第三方应用授权流程](https://open.workbuddy.cn/docs/third-party-app)，请勿向工作台提供客户端的登录凭据。

## 设置自动调用

1. 在运行 BioPack 后端的主机上，按[官方入门指南](https://www.codebuddy.cn/docs/cli/quickstart)安装 CLI。已安装 Node.js 的用户可运行 `npm install -g @tencent-ai/codebuddy-code`。执行 `codebuddy --version` 确认安装。
2. 以运行 BioPack 的系统用户执行 `codebuddy`，选择国内站并登录与 WorkBuddy 订阅相同的账号。切到远程模式时，在远程主机上单独完成这一步。BioPack 不转发本机的 CLI 登录信息。
3. 在工作台「模型设置」选择 **WorkBuddy Code CLI**。模型名可留空，也可填入该账号有权使用的官方模型 ID。点击「检查 CLI」核对命令和所需选项，然后保存。安装后仍找不到命令时，请确认启动 BioPack 的进程能从 PATH 找到 `codebuddy`，必要时在空闲时重启服务。
4. 需要实际试用时，先在 CLI 输入 `/model list` 选取当前账号列出的模型 ID。点击「试用一次（消耗积分）」发送一条固定的 JSON 测试请求，不附带论文、代码、文件或历史对话。测试不会保存或切换设置。成功后仍需点击「保存」用于后续任务。若提示登录，在运行主机的 `codebuddy` 中执行 `/login`。
5. 「检查 CLI」只运行 `--help`，不会发起推理或核对余额。实际使用方案建议、封装或智能映射时，相关提示和材料会发给模型服务，可能消耗积分。请只提交获准发送的内容。账号有多个资源包时，腾讯依照[积分扣减规则](https://www.codebuddy.cn/docs/ide/Account/credits)处理，BioPack 无法指定某一个资源包。

命令行用户可将现有配置的 `model` 段替换为以下内容，其余配置保持不变。

```yaml
model:
  provider: workbuddy
  model: ""
  timeout_seconds: 420
  max_calls: null
```

## 安全和记录

- 无需在 BioPack 输入 WorkBuddy 密码、Cookie、访问令牌或 API Key。请使用已登录的官方 CLI 和官方模型，避免使用自定义模型转发服务。已有任务保留原有的模型配置，实际调用使用执行时该主机上的 CLI 登录账号。
- 每次调用在独立临时目录中使用[非交互模式](https://www.codebuddy.cn/docs/cli/headless)。通过 [CLI 选项](https://www.codebuddy.cn/docs/cli/cli-reference)禁用内置工具、隔离 MCP、关闭会话持久化并限制为一轮。仅接受通过 BioPack 字段校验的 JSON。调用失败不会自动换用其他付费模型。
- 模型调用记录 `usage.json` 只采纳[官方最终用量快照](https://www.codebuddy.cn/docs/cli/stream-json-turn-usage)。`credit_status` 为 `known` 表示已报告当次积分，为 `partial` 表示只收到部分记录，`unknown` 表示没有可用的积分记录。`credits` 是该次报告的消耗量，余额请到腾讯账号查看。未上报的积分和货币成本均留空。

## 早期 R10 检查范围

2026 年 12 月 13 日，在 Windows 的独立临时安装中检查了官方 npm 包 `@tencent-ai/codebuddy-code` 2.191.0 的命令入口和所需选项。自动化测试使用本地模拟响应检查配置、任务快照、工具拒绝、积分解析和错误处理。未登录真实账号，未发出付费请求，未验证实际扣分或该账号在远程主机的可用性。

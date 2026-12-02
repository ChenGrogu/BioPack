# 研究项目工作台

当前源码为 **0.8.5.dev9**，在原有完整功能上保留项目与持久会话，并增加默认英文及 English / 中文切换。语言偏好在两个网页间保持，切换不重置输入或提交执行。旧网页、方法顾问、数据工作区、方法库、REST/MCP、任务队列和容器执行链均保留；此前冻结的实验记录不变。[当前安装与验证](release-0.8.5.dev9.md)、[此前合并检查](release-0.8.5.dev5.md)、[实施方案](workbench-plan-20261130.md)。下文采用中文按钮名称，可在界面顶部选择中文后对应操作。

## 安装与打开

在源码根目录运行：

```bash
python -m pip install -e ".[web,agent,mcp]"
biopack web --port 8765 --state-dir /path/to/persistent-state --connection-file /path/to/connection.json --open
```

也可安装本次交付的 `biopack_rna_atac-0.8.5.dev9-py3-none-any.whl[web,agent,mcp]`。通过“研究项目工作台”（Research workbench）入口或同一服务的 `/workbench.html` 打开项目视图。原主界面 `/` 仍提供全部旧功能，两种视图共用后台。已有浏览器登录继续有效，首次连接可使用启动器或本机 connection.json 的令牌。该文件是私有连接信息，不应分享。源码更新不会替换已运行的旧服务；需要隔离试用时使用独立状态目录和空闲端口，避免打断旧任务。

后台应作为独立终端或系统服务持续运行。关闭浏览器/Electron 不会关闭后台。**退出后台、系统关机与关闭界面不是同一件事**：服务重启后，已运行或准备中的不确定任务标为 interrupted，不自动重做；原来已经排队且未执行的任务按原编号继续排队。可点击取消停止指定任务。

Electron 开发客户端：

```bash
cd integrations/desktop
npm ci
npm test
npm start -- --connection /path/to/connection.json
```

需要 Node.js ≥22.12。首次运行会下载 Electron 45.5.0；可提前执行 `npx install-electron --no`。客户端只连接后台，不启动或终止后台。尚无签名安装器、自动更新、macOS/Linux 桌面验收。详见 [桌面说明](../integrations/desktop/README.md)。

## 一个完整使用流程

1. 新建项目和会话。把论文 PDF、GitHub 仓库地址及版本、标准请求 JSON、请求引用的数据分别添加为材料。文件有 SHA256，记录有不可变的编号与版本。仓库 `HEAD` 是待解析的用户声明；只有来源发现的实际提交回执才是固定版本证据。
2. 在“方法与执行”搜索方法，选择实际交付的一个版本。方法记录保存标准接口、镜像 ID、bundle 校验值、来源和软件清单。文献目录只作为候选，不能直接当成可运行方法。
3. 勾选请求和所有输入文件，点击“检查输入”。相对路径仍相对于请求文件；本地上传布局要求输入为平级文件名。文件扩展名不决定 counts、预测、gene activity 或统计单位。
4. 已有匹配环境时可直接运行固定方法包。新方法在“发现与封装”中先发现来源与接口，再提交封装；继续使用原 Agent 的版本匹配、环境候选、构建和测试机制。没有上传验证请求时，只能按内置样例的实际范围报告结果。
5. 右栏查看阶段、原日志和验证回执。修复后在“上一次任务”中填原编号，再显式提交新尝试。失败不会被覆盖，输入或算法条件不会为通过验证而放宽。
6. 完成后列出并下载结果、方法包和已有 Docker/SIF 文件。保存“经验依据”后，可按同一固定方法版本查询候选经验。新的数据、模型、平台仍需重新验证。

已有方法的常见用法仍归于同一个方法，内部接口/能力可以共享原镜像；新增项目层不会为每个会话或函数重复构建镜像。

## 对话与工具

模型沿用“大模型 API”配置。本轮真实测试使用 Codex `gpt-6-astra`。模型一次读取有编号、版本和事实类型的有界上下文，输出回答和有 schema 的工具建议；**不会自行执行这些建议**。用户可以点击建议，也可以使用固定表单直接执行。模型不可用时，直接选方法、提交和查询已有任务仍可用。

记录区分 `user_requirement`、`source_evidence`、`agent_inference`、`verified_fact`。执行事实只证明回执中写明的范围，例如“输入检查通过”不等于“科学结果正确”。不同项目不能通过工具引用彼此的数据、任务、日志和导出；同项目其他会话的私有对话不进入模型上下文。项目材料与实际执行事实可在项目内共享。

模型建议不开放任意 shell 或 Python 执行工具。来源文本、模型回答和日志均不是系统指令。科学代码继续只在容器中执行；凭据由控制端读取，不写入构建上下文或公开包。

## REST / MCP / 脚本

新增 API：

| 接口 | 用途 |
|---|---|
| `GET/POST /api/projects` | 列出 / 创建项目 |
| `GET/POST /api/projects/{id}/sessions` | 持久会话 |
| `POST /api/projects/{id}/uploads` | 项目内上传 |
| `POST /api/projects/{id}/materials` | 新材料；`previous={id,version}` 追加版本 |
| `GET /api/projects/{id}/records/{record}/versions/{version}` | 精确版本读取 |
| `GET /api/projects/{id}/sessions/{session}/context` | 恢复上下文，不提交任务 |
| `GET /api/workbench/tools` | 可调用工具及实际 JSON Schema |
| `POST /api/projects/{id}/calls` | schema 检查后的持久工具调用 |
| `GET /api/projects/{id}/calls` | 调用日志、实际任务状态 |
| `GET /api/projects/{id}/jobs/{job}` | 项目范围的任务和日志 |

工具包括 source_search、source_discover、method_search、method_select、environment_candidates、input_inspect、input_check、packaging_submit、job_status、job_logs、job_cancel、method_run、artifact_list、result_export、experience_capture、experience_candidates、agent_plan。只有明确定义的工具可调用。

每次调用提供 `session_id`、`request_id`、`tool`、`arguments`。响应丢失时重用同一 request_id 和字节含义相同的参数；相同编号且内容不同会被拒绝。长操作先在一个数据库事务中登记调用和任务，再准备并进入原队列，立即返回编号。重连 GET 不会重建容器。

```json
{"session_id":"<会话编号>","request_id":"my-attempt-0001","tool":"method_search","arguments":{"query":"edgeR"}}
```

MCP 新增 research_projects、create_research_project、research_upload、research_material、research_context、research_tool_catalog、research_tool_call、research_calls；旧工具保持兼容。CLI 脚本示例见 [client.py](../examples/workbench/client.py)。

## 限制与验收口径

- 这是本机单操作者部署的项目上下文隔离，不是多租户权限系统。原全局 REST 接口仍对同一个已认证操作者开放。
- 目前材料列表最多返回最近 200 个记录、每次恢复最多读取 40 个近期相关记录和 25 次会话调用；指定编号可以读取旧版本。模型上下文大小受预算限制，过长会明确失败，不静默删除核心证据。
- 本轮实际闭环复用了此前交付的 edgeR 环境。新增工具的封装桥接已做提交测试，但未把“从新论文开始重新发现、生成、构建和修复”的整条链再测一遍，不能据此新增自动封装成功数。
- 软件版本、接口定义状态、环境构建、运行时执行、结果符合和原方法一致性分别报告。当前目录仍保留 draft 状态；本轮未重跑独立原方法比较，也没有新的科学效果或成本比较。
- 历史经验仅为新任务的候选依据，不是模型自我进化；本轮自动记录的是实际回执、版本、输入引用、失败及补丁文件校验信息，不会从日志推断一个未经证实的通用修复规则。

本轮截图与分层验收见 [交付记录](workbench-delivery-20261130.md)。

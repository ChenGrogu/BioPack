# 网页与编辑器入口

BioPack 0.3 提供同一后台的三种入口。网页是完整工作台；VS Code 提供来源提交和任务侧栏；Codex 通过 MCP 调用同一接口。科学规范、适配、构建和验证仍由 biopack 引擎执行。插件不生成第二套适配器。

## 最快开始

当前 Windows 项目：双击 **Start-BioPack.cmd**。启动器打开带本机连接凭据的网页，默认地址为 http://127.0.0.1:8765。当前工作区已安装依赖和 Docker 基座。后台任务独立于网页；关闭网页不会取消任务，取消请使用任务详情按钮。

首次连接后，同一浏览器会以 HttpOnly、SameSite=Strict 的本机会话记住连接 7 天。新标签页和刷新可以直接访问地址；令牌不再只保存在单个标签页，也不保留在网页存储中。换浏览器、清除 Cookie、会话到期或服务令牌更换后，需要重新连接。

若显示“连接本地工作台”，优先双击启动器；也可以点击“导入本机连接文件”，在 Windows 文件选择框输入 `%USERPROFILE%\.biopack\connection.json`。文件仅在浏览器内读取，不上传为任务数据，无需手动复制令牌。

手动在终端启动（前台运行时 Ctrl+C 停止服务）：

```powershell
.\.venv\Scripts\biopack.exe web --open --state-dir artifacts/web-console
```

新环境先准备 Python 3.11 虚拟环境，再安装：

```bash
python -m pip install -e '.[web,agent,mcp,test]'
biopack web --open
```

源封装还需要可用模型配置、Docker 引擎和可信基座。默认使用已有 Codex 登录、`biopack/core:0.2.0` 和 `biopack/sif-builder:1.5.5`；这些本地镜像尚未发布公共仓库。另一台构建机需按原引擎文档构建/导入基座和 SIF helper，或通过 `--config agent.config.example.yaml` 指定准备好的环境。缺失时报告真实阻塞。构建阶段允许联网下载依赖和调用模型；交付后的分析运行禁用网络且不调用模型。

## 用户操作

1. 在“封装新方法”选择 PDF、添加 GitHub 仓库，按需指定 tag/commit。可提供多个来源；关系由证据核实。
2. 描述完整功能和输入语义，例如“参考转移细胞注释，实测 scRNA counts h5ad”。Agent 查找真实入口并匹配共同接口。
3. 选择内置接口小数据，或上传标准请求 JSON 和其引用的数据。自带测试的路径使用同目录文件名，校验值必须正确。单独的 h5ad 不能代替物种、层、尺度、身份和参考资源声明。
4. 选择“完整封装”或“先识别能力与接口”。任务页显示实际阶段、模型用量、分类证据、冲突拆分、修复和日志，不显示虚构的进度百分比。
5. 下载 bundle.json、run.py、README、镜像和必要资产，按相对路径保存 assets/ 与 evidence/。Docker 归档和 SIF 分开下载，支持 Range，不在浏览器内存中合并大文件。下载链接仅供本机，五分钟过期。

“镜像库”直接运行已登记方法，支持 Docker / Apptainer / SingularityCE。不同方法共享请求的前提是相同 contract 与科学输入条件。Windows 缺少原生运行时会使用 Linux Docker helper；这执行原生 SIF，但不等于裸机 HPC 验证。

界面分别显示目录 draft、生成/构建、接口执行、原方法一致性和各运行时状态。passed 只适用于明确标记的范围；小数据通过不表示任意来源都能自动封装成功。

### PDF 来源与阻塞后的处理（0.3.1）

只上传 PDF 时，系统会追踪明确标注为论文实现的 GitHub 链接，保留页码和原文证据，并固定取得的 commit。引用软件的地址不会全部自动合并进环境；默认最多自动追踪 4 个仓库、总共 12 个来源。取得当前 HEAD 不表示它与论文发表时的代码完全相同。CLI sources.yaml 可用 `follow_paper_repositories: false` 禁用自动追踪。

任务详情的“需要解决的条件”区分代码获取、接口模式、内容验证器、资源和运行错误。点击“补充或修订后重试”会保留已上传的 PDF、仓库、目标与测试数据；修改并提交后生成新任务，旧记录保留。点击重试按钮本身不调用模型。

“完整方法”可以包含多个步骤。来源关系只连接论文/仓库；workflow_links 单独记录步骤依赖，其数据兼容性仍需验证。仅部分步骤匹配时显示“部分通过”，不代表完整流程、镜像构建或科学验收通过。IReNA 的具体情况见 [修复记录](irena-blocker-repair.md)。

## 大模型 API

网页左侧“大模型 API”提供服务商预设、Base URL、Model Name、API Key、调用预算与连接测试。保存用于后续新任务；排队任务保持提交时的配置。已有镜像运行不调用模型。使用范围、凭据保护和 CLI 示例见 [模型 API 指南](model-api.md)。

## VS Code

扩展菜单 → **Install from VSIX…** → 选择 `artifacts/biopack-console-0.3.0.vsix`。打开 BioPack 活动栏，使用“封装分析方法”“刷新任务”“打开工作台”；也可对 PDF 文件右键。快捷上传限制 50 MiB，大文件或自带标准测试使用网页。

插件默认读取 `~/.biopack/connection.json`，令牌同时放入 SecretStorage，不写普通设置。启动服务时打开本项目或设置 `biopack.projectRoot`；自定义 Python 设置 `biopack.pythonPath`。要求受信任工作区。当前验证了本地桌面扩展宿主，Remote SSH / Dev Containers 未验收。

## Codex

最直接的接入：双击 **Install-BioPack-Codex.cmd**。它登记本地 MCP 启动命令，不修改模型凭据。重新打开 Codex 对话加载工具，并保持网页服务启动。等价命令：

```powershell
codex mcp add biopack -- E:\paper2container\.venv\Scripts\biopack-mcp.exe
```

通用安装且 biopack-mcp 位于 PATH 时：

```bash
codex mcp add biopack -- biopack-mcp
```

可直接说：“用 BioPack 把这篇 PDF 和仓库里的细胞注释功能打包，Linux CPU，离线运行，用小数据验证。”MCP 提供健康检查、接口查询、指定文件上传、提交、状态、取消、方法运行和下载；0.4.0 新增方法目录、咨询、查询咨询与生成封装草稿，共16个工具。长任务立即返回 ID，再读取真实进展。咨询使用方式见[方法顾问](method-advisor.md)；更新后需重连 MCP 发现新工具。

本地插件包位于 `integrations/codex/`，含 portable plugin.json / mcp.json、兼容 manifest 和方法封装 skill。在**已激活 BioPack 环境（biopack-mcp 位于 PATH）**的终端中：

```powershell
codex plugin marketplace add E:\paper2container
codex plugin add biopack@biopack-local
```

MCP 单独登记与插件登记选一种，避免重复工具。插件未发布公共市场。格式依据：[OpenAI 插件打包](https://developers.openai.com/plugins/build/plugins)、[VS Code 扩展清单](https://code.visualstudio.com/api/references/extension-manifest)、[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)。

## 运维与边界

- 只监听 127.0.0.1，API 要求令牌或经令牌认证后签发的有效浏览器会话，拒绝跨站 Origin / Fetch Metadata 和非本机 Host。当前是本地单用户版本，不直接用于公网多租户。
- SQLite 持久队列，一次运行一个任务。启动中断的任务标记 interrupted，不自动重复模型调用/构建；排队任务继续。
- `--state-dir` 保存上传文件、模型痕迹和产物。提交的源内容可能发给所配置模型服务，并非纯本机推理。不要公开 connection.json、token、模型凭据或私有源文件。
- 上传和请求路径受任务目录限制；内容再次通过科学验证器。单文件 512 MiB；自带测试上限 8 CPU、16 GiB、单次分析 1800 秒；整个任务 2 小时。大型生产数据用 CLI/集群流程。
- 容器暂存输入、工作区与缓存放在用户目录 `~/.biopack/runtime-jobs/`，可用 BIOPACK_JOB_ROOT 覆盖；分析不要求安装目录可写。
- 取消停止所属工作进程树，并清理带该 job 标签的运行容器，不影响其他容器。失败记录和文件保留供审计，当前不自动删除。
- 前台服务 Ctrl+C 关闭。后台启动日志在 artifacts/web-console/；浏览器关闭不等于服务停止。
- 界面完成不等于 40 类科学验收完成。原科学缺口见 acceptance.json；入口验证单列 acceptance-ui.json。

## 复现验证

```powershell
.\.venv\Scripts\python.exe -m pytest evaluation/tests/test_console.py -q
.\.venv\Scripts\python.exe evaluation/console_runtime.py
.\.venv\Scripts\python.exe evaluation/check_codex_plugin.py
cd evaluation/ui
npm ci
npx playwright install chromium
npx playwright test
```

运行时测试需要本机已登记的两种生成方法和实际容器；浏览器测试需要后台服务和 PCA 交付包。Codex 检查使用隔离且无凭据的配置目录，不改用户全局配置。evaluation/ui/submit-package.js 是会实际调用模型并构建镜像的开发案例，不属于免费静态测试。

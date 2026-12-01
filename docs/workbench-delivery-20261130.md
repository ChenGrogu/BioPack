# 研究项目工作台开发版交付

版本 **0.8.5.dev1**，日期 2026-11-30。当前工作树的增量交付保留原网页、CLI、REST/MCP、方法库和 Docker/SIF 执行链。此前冻结的 GPB 候选、14 个工作流与两篇论文记录没有改写，没有新增论文成功率或成本比较。

## 已完成

- 持久项目、会话、带编号与版本的材料；关联固定方法包、软件清单、来源提交、输入、执行任务及验证回执。
- 17 个有 schema 的工具，覆盖检索、选择、检查、封装提交、查询、取消、运行、导出和经验候选。长操作先持久登记任务，再进入原队列；同编号不同参数被拒绝。
- 来源证据、用户要求、Agent 推断和执行事实分别标记。项目之间检查输入/任务/引用范围，同一项目其他会话的私有对话不自动进入上下文。
- 取消准备任务后不能重新入队；服务重启不会自动重复不确定的构建/分析。已有任务、bundle 版本和失败不覆盖。
- 新网页和 Electron 薄客户端。桌面退出不管理后台生命周期，凭据留在主进程，renderer 关闭 Node 并启用隔离和 sandbox。
- 经验保存实际回执、版本、运行条件、输入引用、失败与补丁文件依据；候选经验始终要求重新验证。

## 实测与边界

| 项目 | 实际结果 |
|---|---|
| 软件检查 | 831 passed，2 skipped；日志保留 |
| 标准目录 | 隔离目录检查通过；40 个初始任务族、91 profiles，validated 仍为 0 |
| 干净安装 | wheel 在独立环境、仓库外工作目录和 `-I` 下安装与检查通过；静态网页、持久项目、目录及 MCP 模块通过 |
| 网页闭环 | 真实 PDF、标准请求及 GSE290979 完整培养输入（31 × 19,417）→ 固定 edgeR → 数据检查 → Docker 分析 → 重连 → 下载 → 经验记录，通过 |
| Docker | edgeR 4.0.2，实际两次分析约 18.30 和 17.05 秒，均通过；第二次用于验证客户端关闭后后台继续执行 |
| SingularityCE | 4.6.0-noble，原生 SIF 经既有 Linux helper 执行约 43.49 秒，通过；不是直接 HPC 验收 |
| 模型 | Codex `gpt-6-astra` 一次实际项目上下文调用通过；模型调用约 132.86 秒，成本未采集。回答没有新工具建议，没有重复提交分析 |
| Electron | Windows x64、45.5.0；实际运行中关闭窗口后分析完成，重开任务编号一致，后台仍存活 |
| MCP | 独立安装环境的真实 stdio 调用通过：项目恢复、17 个工具 schema、方法检索；没有新增分析任务 |

Docker 两次核心表的 SHA256 相同：`176835f0df0272ed3930ecfa07176fd8ec743d732509d7ec6d57dd7e949555c8`。这用于核对本轮同请求执行，不代替独立原方法一致性实验。来源、请求、输入、镜像和运行时校验值均在回执中。

**尚未验证：** 新论文从零发现—生成—构建—修复的整链重测、新 OCI/SIF 构建、Apptainer、直接 HPC、Linux/macOS 桌面、签名安装器。本轮闭环复用了此前交付的真实环境。封装和来源发现桥接已做持久提交测试，不能描述为又完成一次自动封装。

保留的前置失败包括：参考仓库 git 克隆网络中断、初始 WSL/Docker 查询超时、第一轮 UI 等待失败、一次排队任务等待超时、Electron 下载/解压问题、D 盘构建缓存中的解释器拒绝访问，以及 MCP 检查脚本最初错误读取列表文本块。成功均来自单独的新尝试，原记录未删除。其中排队等待的根因未确定，原任务已显式取消。操作员全局方法库还有一个旧接口配置检查错误，本轮没有改写该库；独立开发库和干净安装的目录检查通过。

## 交付位置与启动

源码、wheel、校验清单和运行说明收集在 `D:/BioPack/workbench-development-20261130/release/`。可试用的独立安装后台位于 [http://127.0.0.1:8772/workbench.html](http://127.0.0.1:8772/workbench.html)，复用了本轮持久项目 DB，原 8765 工作台没有替换。

首次在浏览器打开可使用下列命令，它不会打印令牌：

```powershell
.venv\Scripts\python.exe scripts/open-workbench.py --connection D:/BioPack/workbench-development-20261130/attempt-02/connection.json
```

通用安装、MCP 和从头操作见 [使用说明](workbench-guide.md)。桌面源码见 [桌面说明](../integrations/desktop/README.md)。当前机器经校验的 Electron 二进制可用于试用：

```powershell
& E:/paper2container/.runtime/workbench-electron-native/electron.exe E:/paper2container/integrations/desktop/main.cjs --connection D:/BioPack/workbench-development-20261130/attempt-02/connection.json
```

这是官方 Electron 运行时，不是签名的 BioPack 安装包；其他机器应按 npm/lockfile 安装客户端。

实际证据：

- [分层验收 JSON](../artifacts/workbench-development-20261130/acceptance.json)
- [软件检查日志](../artifacts/workbench-development-20261130/pytest-final.log)
- [网页闭环](../artifacts/workbench-development-20261130/ui-attempt-03/report.json)
- [桌面关闭时仍在运行的真实分析](../artifacts/workbench-development-20261130/electron-attempt-03/report.json)
- [真实 MCP 调用](../artifacts/workbench-development-20261130/mcp-04/report.json)
- [独立安装](../artifacts/workbench-development-20261130/wheel-install.json)

![实际 Electron 界面](../artifacts/workbench-development-20261130/electron-final/electron-workbench.png)

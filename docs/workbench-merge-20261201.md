# 新旧功能合并确认（2026-12-01）

## 最新交付：0.8.5.dev5，已推送

根据后续“核查、显示 Logo、白色背景、推送 GitHub”的要求，已完成合并版真实运行检查并推送至 [GitHub main](https://github.com/Alice-chenjj/BioPack/commit/236f78d7f69667ce2eb1ea933892d93f264da5e2)。远端与本地提交一致，Git 工作目录干净。

新旧功能共同保留，白色主题和 BioPack 官方 Logo 已应用。1012 项软件检查通过、2 项跳过，独立 wheel 安装通过。真实 GSE290979 培养数据通过 Docker 和原生 SIF（现有 SingularityCE helper）分析；取消、恢复、桌面关闭后后台继续执行、MCP 和一次 Codex 模型调用已实测。没有新增镜像构建、独立原方法比较或 GPB 自动封装成功率。

- [实际截图](../artifacts/github-publication-20261130/recreated-repository/docs/workbench-screenshots-20261201.md)
- [检查结果与限制](../artifacts/github-publication-20261130/recreated-repository/docs/release-0.8.5.dev5.md)
- 本机启动器：`E:/paper2container/Open-Merged-Workbench.cmd`。读取本机连接文件，不显示令牌；打开当前独立预览服务 8773，原 8765 服务未替换。
- 源码、wheel、安装说明和 SHA256 索引：`D:/BioPack/workbench-merge-20261201/release-final/`。
- Git 推送和发布审查收据：`D:/BioPack/workbench-merge-20261201/publication-receipt.json`、`publication-final-audit.json`。

下方保留合并初始检查点，版本号和“暂不推送”是当时状态。

## 初始合并检查点（历史）

用户要求：新版本在旧版本完整功能上增加研究项目工作台；暂不推送 GitHub。

已在独立本地候选中完成 **0.8.4rc16 + 0.8.5.dev1 工作台 → 0.8.5.dev2** 的增量合并。当前开发目录和正在运行的服务没有被替换，旧任务、方法包版本、失败证据均保留。

- 旧版 40 个 REST 路由全部保留，旧 MCP 函数不变。
- 419 个适配器、接口及数据规范文件字节一致，没有删除旧包文件。
- 旧网页、CLI、方法顾问、数据工作区、方法库、环境复用、构建修复及 Docker/SIF 执行与新增项目会话共同存在。
- 全量和补充软件检查 **1010 passed、2 skipped**；独立 wheel 安装和新旧 API 检查通过。
- 失败日志保留；本轮未增加容器分析、原方法比较或 GPB 成功率声明。
- 没有创建或推送新的 Git 提交，没有切换生产服务。

合并代码：`E:/paper2container/artifacts/github-publication-20261130/recreated-repository/`。

安装包：`D:/BioPack/workbench-merge-20261201/wheel-01/dist/biopack_rna_atac-0.8.5.dev2-py3-none-any.whl`。

详细能力映射与验收见[合并说明](../artifacts/github-publication-20261130/recreated-repository/docs/release-0.8.5.dev2.md)。

# BioPack Desktop 0.8.5.dev20 — Windows 本地程序包

独立 Windows x64 程序复用 dev19 完整功能，内置 Electron 45.5.0、CPython 3.13.17、MinGit 2.56.1.2 与从干净 wheel 安装的 BioPack。无需浏览器或单独安装 Python / Node。用户材料、任务、模型设置及环境索引在程序目录之外保存，旧服务可以通过本地连接文件接入。

[下载预发布版](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.20) · [使用说明](desktop-standalone.md) · [Docker/SIF 配置](desktop-runtime-setup.zh-CN.md) · [English setup](desktop-runtime-setup.md) · [构建脚本](../scripts/build-desktop.py) · [桌面源代码](../integrations/desktop)

2026-12-08 的 GitHub 发布包沿用已检查的程序与 wheel，仅补充中英文配置说明、离线帮助、匹配默认基础镜像的配置示例和 SIF helper 配方。原便携包保留；发布包重新计算校验值。源代码归档来自发布提交，不包含本机未提交的稿件和实验中间文件。程序与配置分别校验，不增加科学分析成功次数。

![Packaged Windows workbench](assets/desktop-dev20/workbench.png)

截图来自本轮 `ui-04` 的真实打包程序，展示已保存项目；不是论文分析结果。Release 的验证附件保存原桌面、服务和 Docker 传输回执，包含失败尝试与未验证项。

## 本轮实际检查

- 打包后的 exe 创建项目、英文/中文切换、各旧功能入口、本地方法索引查询、关闭后后台保留、重新打开后恢复项目均经过检查。测试时从 PATH 去除了系统 Python、Node 和 Git。
- Windows 原生窗口通过 computer-use 查看；用 Alt+F4 关闭后，服务 PID 与状态保持，再次启动显示同一已保存项目。
- 真实独立 Python 服务检查通过：启动、身份认证、同目录重复启动拒绝、存在准备中任务时拒绝停止、取消保留任务记录、空闲停止、重启后不重复提交。任务取消检查使用明确标记的控制层故障夹具，不是科学分析。
- 目录检查保留 40 个初始化任务族、95 个 profile；validated profile 仍为 0。定义状态不因桌面打包而升级。
- 初次软件回归 1,089 项通过、4 项因测试环境缺少可选 Scanpy 失败、2 项跳过。另置完整分析测试依赖后，相关系统及桌面测试 40 项通过、1 项跳过，覆盖原来的四项失败。另一次全量运行日志未形成完整总结，作为未完成尝试保留，不据此额外声明一次全量通过。
- 原生 Docker 29.6.2 的实际只读输入/可写输出传输检查通过，使用本机已有 Python 镜像、禁用容器网络。这仅验证传输，不新增科学分析或原方法一致性结果。SIF 与新的论文封装未在本轮重复实验。

## 保留的问题与边界

首次桌面状态端点被既有静态目录路由遮挡，已修复路由顺序并重新打包；原失败保留。D 盘新下载 Python 可读、签名有效，但本机启动返回 WinError 5；E 盘同版本可运行，本轮程序与运行检查使用 E 盘。未修改系统安全设置。

Electron 的调试连接在自动化关闭后会保持主进程，测试脚本仅清理自己启动的调试进程；原生窗口关闭行为另行检查。工程测试日志、各打包尝试、界面截图和回执保存在 `results/desktop-20261207/`。这些文件不随用户数据一起打包。

交付是未签名便携包，无自动更新；尚未验证 macOS/Linux 桌面包、Windows 安装器或全新虚拟机。Docker/SIF 与模型访问仍需用户配置。构建工具的开发依赖审计和程序内依赖清单分别保存；构建工具不进入运行包。原有 CLI、REST、MCP、科学适配器和运行时传输实现未替换。

## 参考实现

核对了 synthetic-sciences/OpenScience 的 [main.mjs](https://github.com/synthetic-sciences/openscience/blob/main/frontend/desktop/src/main.mjs)（blob `7256f7c6c6c8a8da43762926232811beebc70d4c`）及 [electron-builder.mjs](https://github.com/synthetic-sciences/openscience/blob/main/frontend/desktop/electron-builder.mjs)（blob `d085cfcae774501ce7a983d703e0edface108d3b`）。参考其本地服务及内置资源组织方式，继续使用 BioPack 自己的 Python 队列、项目记录和容器边界，未迁移 Agent 内核。

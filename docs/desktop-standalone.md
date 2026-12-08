# BioPack Desktop

[下载 Windows 便携版](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.20) · [Docker / WSL / SIF / 模型配置](desktop-runtime-setup.zh-CN.md) · [English setup](desktop-runtime-setup.md)

## Windows 本地使用

将整个 ZIP 解压到本机固定目录，然后双击 **BioPack.exe**。不需要安装 Python、Node.js，也不需要打开浏览器或手动启动服务。请保留 exe 旁的全部文件。默认英文，页面右上角可切换中文。

第一次启动创建一个空的本地工作台，默认数据目录为 `%LOCALAPPDATA%\BioPack`。项目、材料、对话、方法包和任务记录存放在程序目录之外。关闭窗口后，本地后台继续处理已提交的任务；再次打开恢复同一个服务。关机后未完成的分析不会自动重做，需检查记录并显式提交新尝试。

菜单 **BioPack → Connect to existing workspace / 连接已有工作台** 可以选择正在运行的旧版服务的 connection.json。它不会移动、复制或覆盖旧任务。回到内置服务使用 **Open local workspace**。版本不同的既有服务不会被强制替换。

## 一次使用流程

1. 新建研究项目，导入 PDF、仓库地址与版本或本地数据。
2. 在 Model API 配置模型连接。API 模式无需 Codex CLI；Codex 模式需要另行安装并登录 Codex。
3. 在 Prepare 说明想用的方法、输入格式和运行要求，获取建议后由用户提交。
4. 查看构建与验证状态。失败记录保留，修复提交创建新尝试。
5. 下载方法包、使用说明、Docker/SIF 镜像和结果。原有数据转换、方法推荐、方法库、接口目录和 benchmark 准备均在 Tools 菜单中。

启动桌面、浏览已有记录和本地方法索引不需要联网。来源下载、模型 API 和首次构建仍可能需要联网。已导出且具有全部必要资产的方法包才可按其说明离线执行。

## 运行环境

Docker（Linux containers）仍由用户安装和管理。普通 Windows Docker Desktop 使用 `runtime.json` 中的 `{"wsl_distribution":""}`；只有使用自己维护的 WSL 运行环境时才填写发行版名称，该配置会调用所选发行版。SIF 运行保持原有 Apptainer / SingularityCE / Docker helper 路径。程序包内置 MinGit，用于仓库源码解析。模型凭据仅保存在本机，不随程序包交付。首次基础镜像、SIF helper 和存储配置请按上方配置说明执行。

## 存储与维护

可用命令行指定 D 盘等持久目录：

```powershell
.\BioPack.exe --data-dir "D:\BioPack-Desktop-Data"
```

以后使用相同参数或创建指向该命令的快捷方式。大镜像和输入请放在空间充足的磁盘。不能在仍有任务运行时移动/删除数据目录或当前程序目录。菜单 **Open data folder** 可定位服务日志 `service.log`；`connection.json` 含私有令牌，不要分享。

菜单 **Stop local service and exit** 只在没有活动任务和写入请求时停止后台。普通关闭窗口会保留后台。程序不设置开机自启，不自动更新，不需要管理员权限。当前提供 Windows x64 未签名便携包，macOS/Linux 桌面包和签名安装器尚未验证。

CLI 使用 `BioPack-CLI.cmd --help`，或 `resources\python\python.exe -m biopack --help`。CLI 不自动读取桌面数据目录，请按配置说明设置 `BIOPACK_RUNTIME_CONFIG` 等路径。MCP 使用 `resources\python\python.exe -m biopack.mcp_server`，并指向正确工作台的本机连接文件。网页、REST 与原 CLI 继续保留。

## 构建与来源

源码 `integrations/desktop`，构建脚本 `scripts/build-desktop.py`。从干净 wheel 安装依赖到 CPython 嵌入式运行时，并用 Electron 打包。软件清单在 `resources/python-packages.json`，文件校验在 `package-manifest.json`。运行时仅本机回环监听，界面关闭 Node 集成并启用 sandbox；科学程序仍在容器执行。

参考 [OpenScience 的桌面主进程](https://github.com/synthetic-sciences/openscience/blob/main/frontend/desktop/src/main.mjs)与[打包配置](https://github.com/synthetic-sciences/openscience/blob/main/frontend/desktop/electron-builder.mjs)的本地服务和内置资源组织方式。未引入其 Agent 内核或执行逻辑。

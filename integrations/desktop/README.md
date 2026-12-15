# BioPack 桌面客户端

使用 Windows 便携包请参阅[工作台使用说明](../../docs/studio-r10-guide.zh-CN.md)。以下说明供从源码构建 Electron 桌面客户端时使用。

构建需要 Python（带 pip）、Node.js ≥22.12 和联网环境：

```powershell
cd integrations/desktop
npm ci
cd ../..
python scripts/build-desktop.py --work E:/biopack-build/new-attempt --output E:/biopack-build/output
```

每次使用新的 work 目录。脚本从干净源码快照构建 wheel，安装锁定直接依赖，记录全部解析出的依赖版本与下载校验。打包配置不会收集操作者数据库、凭据或虚拟环境。已有 stage 可用 `--package-only` 重做桌面外壳，最终包需重新检查。当前未签名，无自动更新。

复用研究项目网页和原 Python 后台。先启动独立服务，再启动客户端。关闭窗口不会关闭服务，也不会取消分析。

```bash
python -m pip install -e ".[web,agent,mcp]"
biopack web --port 8765 --state-dir /path/to/biopack-state --connection-file /path/to/connection.json
```

从本仓库安装 Python 时使用 `python -m pip install -e ".[web,agent,mcp]"`。另一终端：

```bash
cd integrations/desktop
npm ci
npm test
npm start -- --connection /path/to/connection.json
```

Windows 的磁盘路径可直接使用。也可设置 `BIOPACK_CONNECTION_FILE`；未提供外部连接时，客户端恢复上次选择，或启动自身本地服务。不得分享连接文件。Node.js/npm 只用于客户端开发安装；Electron 版本固定于 lockfile。首次安装需要联网下载依赖，分析任务仍按请求离线执行。

凭据只由主进程读取。页面使用 HttpOnly cookie；Node 集成关闭，上下文隔离和 sandbox 开启，拒绝远程导航、新窗口、WebView 和权限申请。后台必须是受信任的本机单用户服务。这不是多用户访问控制或对宿主管理员的安全隔离。

实现依据：[Electron security](https://www.electronjs.org/docs/latest/tutorial/security)。

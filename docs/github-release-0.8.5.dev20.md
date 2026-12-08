## BioPack Desktop for Windows

A standalone Windows x64 application containing the complete BioPack workbench, Python and Git. Extract the whole ZIP and open **BioPack.exe**. No browser, separate Python installation or Node.js installation is needed.

- Projects, materials, conversations, packaging, method/image library, data preparation, recommendations and benchmark preparation remain available.
- Closing the window keeps the local service and submitted jobs running. Reopening reconnects to saved state. An explicit idle-stop command is available.
- English is the default interface; Chinese can be selected. The local Help window includes both languages.
- Existing workspaces can be connected through their local connection file without moving their jobs.

### Download and configure

Download **BioPack-Desktop-0.8.5.dev20-Windows-x64.zip**, extract all files, and run `BioPack.exe`. The default workspace is `%LOCALAPPDATA%\BioPack`. To use another drive:

```powershell
.\BioPack.exe --data-dir "D:\BioPack-Desktop-Data"
```

**Docker is installed separately.** Start Docker Desktop with Linux containers before building or analysing. The desktop ZIP does not include scientific method images, reference datasets, SIF helper images or model credentials.

Read [Docker / WSL / SIF / model setup (English)](https://github.com/ChenGrogu/BioPack/blob/v0.8.5-dev.20/docs/desktop-runtime-setup.md) or [中文配置说明](https://github.com/ChenGrogu/BioPack/blob/v0.8.5-dev.20/docs/desktop-runtime-setup.zh-CN.md). The same instructions are available offline through **Help → User guide**, `READ-ME.html`, and the separate **Setup.html** download. They cover the base image, helper build order and SHA256, separate workspace/image storage, CLI configuration and offline method delivery.

![Actual packaged workbench](https://raw.githubusercontent.com/ChenGrogu/BioPack/v0.8.5-dev.20/docs/assets/desktop-dev20/workbench.png)

### Release files

| Asset | Use |
|---|---|
| `*-Windows-x64.zip` | Complete portable application |
| `*-source.zip` | Source from the tagged release commit |
| `biopack_rna_atac-0.8.5.dev20-py3-none-any.whl` | Python controller distribution; dependencies installed separately |
| `*-Setup.html` | Standalone English/Chinese setup instructions |
| `*-validation.zip`, `*-acceptance.json` | Desktop, service and Docker transport evidence, attempts and limitations |
| `*-release.json`, `*-SHA256.txt` | File sizes, source revision and checksums |

On Windows, check a download with `Get-FileHash -Algorithm SHA256 <file>` and compare it with the SHA256 index. For the Python distribution, use Python 3.11+ and install the local wheel with the `[web,agent,mcp]` extras. This is a different installation route from the self-contained desktop ZIP.

### Validation and limitations

The tested application payload is retained; the December 8 release adds setup documentation, public configuration examples and helper recipes. Actual packaged-app checks cover project persistence, language switching, existing feature pages and reconnecting. Service checks cover authentication, duplicate starts, cancellation and idle-stop protection. Docker was tested with read-only input and writable output, without container networking. That check is runtime transport evidence, not a scientific analysis.

The initial software regression had 1,089 passed, four missing optional Scanpy-dependency failures and two skipped tests. With separate analysis test dependencies, 40 related system/desktop checks passed and one was skipped, including all four initial failures. A further full run did not produce a complete summary and is not counted as passed. Details and earlier failed packaging attempts remain in the acceptance record.

This is an **unsigned portable pre-release**. New scientific analyses, SIF revalidation, a clean Windows VM, Linux/macOS desktop packages and signed installers were not validated for this desktop release. Model suggestions remain user-triggered. Existing scientific evidence is not recounted as new automatic packaging success.

### 中文快速说明

完整解压 Windows ZIP 后双击 **BioPack.exe**；旧版各功能继续保留。Docker、SIF helper 和模型账号需要自行配置，具体步骤与故障排查见上方中文说明，包内也有离线帮助。关闭窗口不会停止后台任务；需要停服务时使用 **BioPack → Stop local service and exit**。当前是未签名便携预发布版，不含个人任务库、连接令牌或凭据。

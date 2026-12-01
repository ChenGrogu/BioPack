# BioPack for VS Code

Local companion for the BioPack RNA/ATAC packaging engine. Install the `.vsix` using **Extensions → Install from VSIX…**. Start BioPack's web service first, or open the project and run **BioPack: 启动本地服务**. Python must have `biopack-rna-atac[web,agent]` installed and Docker must be available for builds.

Use the BioPack activity bar to submit PDF / GitHub sources, inspect persistent job records, cancel a selected job, or open the web console to run methods and download Docker archives/native SIF. Right-click a PDF in Explorer to submit it. Workspaces must be trusted. A local connection file is read from `~/.biopack/connection.json`; its token is also kept in VS Code SecretStorage. No external server or telemetry is used by this extension. Source packaging itself may use configured model providers and download dependencies.

Settings: `biopack.projectRoot`, `biopack.pythonPath`, `biopack.connectionFile`. This release supports the local desktop extension host; remote/virtual workspaces and a public multi-user service are not validated. Scientific coverage is reported by the engine's evidence, not by extension installation.

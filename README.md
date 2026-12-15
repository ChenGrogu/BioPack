<p align="center">
  <img src="docs/assets/biopack-logo.svg" width="320" alt="BioPack">
</p>
<p align="center"><strong>Package RNA and ATAC analysis tools and run them locally or over SSH.</strong></p>
<p align="center">
  <a href="https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/BioPack-Web-r10.9.zip"><strong>Download for Windows x64</strong></a> ·
  <a href="https://hub.docker.com/u/chengrogu">Docker Hub</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#remote-linux">Linux &amp; SSH</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

**Build history** groups previous attempts by project. Review progress, inspect errors and download the same versioned files used by the image library.

**BioPack Web R10.9** · [0.8.5.dev30 pre-release](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.30) · [SHA-256 checksums](https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/SHA256SUMS.txt)

**Choose an image format.** Build Docker, SIF or both. SIF-only builds use Apptainer or SingularityCE directly and require unprivileged builds, registry access and access to dependency sources. Download the matching `Dockerfile` or `Apptainer.def` and `build-context.zip` from the packaging history or image library. Follow `BUILD.txt` to rebuild.

Choose from **92 published base images** or bring a paper or GitHub repository to package a method. BioPack records the source, software versions, input and output specifications, and validation results for each packaged workflow. BioPack covers single-cell and single-nucleus RNA, scATAC, RNA+ATAC multiome, spatial RNA/ATAC, bulk RNA and bulk ATAC.

![BioPack image library showing the local download folder, Docker Hub source and per-image Pull buttons](docs/assets/screenshots/web-r10.5/library-en.png)

## Quick start

1. **Start the workbench.** Extract the entire [Windows ZIP](https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/BioPack-Web-r10.9.zip) into a new folder. Keep `Web.dat`, the wheel and `cpython-*.tar.gz` together. Double-click `Start-BioPack.cmd` to open the app in your browser. Python and Git are included.
2. **Choose where to work.** Under **Run location → Local**, keep the default workspace or select an empty folder for uploads, jobs and results. For a server, follow the [SSH steps](#remote-linux).
3. **Find a tool.** Open **Image library → Base images** and search for `Cutadapt`. You can browse and download images without a model account. Importing or running these Docker images requires a [Docker Linux engine](docs/studio-r10-guide.zh-CN.md#docker-与-sif) on the selected machine.

Upgrading from an earlier Web package? Wait for jobs to finish, then run the old folder’s `Stop-BioPack.cmd` before opening the new one. Keep the old workspace and installation.

## Pull an image and find it in My methods

Browse [BioPack repositories on Docker Hub](https://hub.docker.com/u/chengrogu), open the [Cutadapt image](https://hub.docker.com/r/chengrogu/biopack-cutadapt), or check the [full list of image tags and digests](biopack/market/published.json).

| Step | What to do |
| --- | --- |
| Choose storage | In **Download settings**, set an absolute folder or leave it blank for the workspace’s `images` directory. Use Docker Hub directly or enter a trusted HTTPS mirror prefix. |
| Download | Click **Pull**. BioPack checks the published digests before saving the `.oci.tar` archive. Docker manages its own image storage separately. |
| Import | Click **Import to Docker**, then **View method**. The image now appears in **My methods** in this workspace. Expand the entry to copy its tag or open the upstream documentation. |

![Cutadapt in My methods after Docker import, showing its CPU tag and links to the usage guide and upstream project](docs/assets/screenshots/web-r10.5/methods-en.png)

The [catalogue](biopack/market/published.json) lists **79 CPU and 13 GPU** variants for `linux/amd64`. Images, model weights and GPU drivers are separate downloads. An imported image supplies a software environment. **Run example** is available for registered workflows with an example. Validation applies to the recorded method version, inputs and runtime.

## Remote Linux

1. Confirm the host fingerprint with the server administrator, then connect once with `ssh -p 22 lin@server.example.org` using your own address. The server must allow command execution and local port forwarding.
2. Select **Run location → Remote server**. Enter the SSH host, port and a new absolute workspace path such as `/home/lin/biopack`. Leave the password blank to use a key, or enter the SSH account password for this connection.
3. Click **Connect & set up**. Once the sidebar shows the server name, downloads, Docker operations, jobs and model calls use the server. After a disconnect, reconnect to the same workspace with the same wheel and check existing jobs before retrying.

![Remote server form with an illustrative SSH host, port 22, empty password and a Linux workspace path](docs/assets/screenshots/web-r10.5/ssh-en.png)

For initial setup, the full Windows ZIP supplies a private CPython 3.11, Linux wheels and a version-specific Docker image. Keep `offline.json`, `linux-wheels.zip` and `linux-core.tar` next to the wheel. Use an x86_64 Linux host with glibc 2.17+ and Git. Docker builds require a local Docker engine. For SIF-only builds, select the SIF option before connecting to a new workspace. Downloads of additional methods and model calls still require network access. See [Linux deployment](docs/linux-deployment-r10.zh-CN.md).

## Package a method

1. Open **Model settings** and choose Codex Desktop, an API provider, Codex CLI or WorkBuddy Code CLI. Save Codex Desktop in a trusted SSH workspace to run containers there and send model requests to the engine bundled with your local app. Keep the local service running and save again after reconnecting. For a CLI, sign in on the machine running the job. WorkBuddy desktop sign-in alone does not configure the CLI.
2. In **Image packaging**, add a paper or repository, choose a version or commit, and supply the relevant test inputs. Describe the expected output and the checks you need.
3. Confirm the build mode and select **Build and validate**. Review the build logs, outputs and validation record before reusing the package.

<details>
<summary>See a Scanpy packaging request</summary>

![Example Scanpy request for per-cell quality metrics from an h5ad file, before submission](docs/assets/screenshots/web-r10.5/packaging-en.png)

This example shows how to describe the request before starting a build.

</details>

Use **Suggestions** to explore methods for your data. **Data conversion** supports CSV/TSV, h5ad, RDS and QS with a [separate conversion component](docs/studio-r10-guide.zh-CN.md#共享转换组件与离线方法包).

## Install from source

Use Git and Python 3.11+ with `venv`. Run the commands from a clean checkout.

```bash
git clone --branch v0.8.5-dev.30 --depth 1 https://github.com/ChenGrogu/BioPack.git
cd BioPack
```

**Linux with a local browser**

```bash
bash scripts/install.sh
bash scripts/start-console.sh
```

**Windows PowerShell**

```powershell
.\Install-BioPack.cmd
.\Start-BioPack.cmd
```

For SSH provisioning from source, download the [matching wheel](https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/biopack_rna_atac-0.8.5.dev30-py3-none-any.whl) and set `BIOPACK_DEPLOY_WHEEL` to its absolute path **before** starting the console. Keep that file for reconnects. The Windows ZIP configures this automatically.

<details>
<summary>Command line and standalone packages</summary>

Activate the virtual environment. The following example uses the bundled synthetic input, Ward clustering and a configured Codex CLI. For API access, adapt the [API configuration example](agent.api.config.example.yaml).

```bash
biopack catalog check
biopack build --output artifacts/base-build
biopack package --sources examples/quickstart-sources.yaml --config agent.config.example.yaml --output artifacts/quickstart-job
biopack run --bundle path/to/bundle.json --request path/to/request.json --runtime docker --output results/run-01
```

Replace the paths with your files. Input paths are relative to the [request file](examples/fixtures/cluster.json). Choose an empty output directory. From a complete delivery folder, you can also run the included launcher without installing BioPack or connecting a model.

```bash
python3 run.py --request /data/request.json --output /results/run-01 --runtime docker
```

For an available SIF image, use `--runtime apptainer` or `--runtime singularity` with the corresponding runtime installed.

</details>

## Documentation

- [R10.9 workbench guide](docs/studio-r10-guide.zh-CN.md) · [Linux deployment](docs/linux-deployment-r10.zh-CN.md) · [WorkBuddy accounts](docs/workbuddy.zh-CN.md) (Chinese)
- [Docker and SIF](runtimes/README.md) · [Packaging agent](docs/agent.md)
- [Standard interfaces](docs/core-interfaces.md) · [Output specifications](docs/output-semantics.md)
- [Report an issue](https://github.com/ChenGrogu/BioPack/issues) with the version, OS, steps and sanitized logs. Remove passwords, tokens and private data.

## Development (Git checkout)

```bash
python -m pip install '.[web,agent,test]'
python -m pytest -q
biopack catalog check
```

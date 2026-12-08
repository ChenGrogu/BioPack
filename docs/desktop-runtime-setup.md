# BioPack Desktop: Docker, SIF and model setup

[中文配置说明](desktop-runtime-setup.zh-CN.md) · [Desktop guide](desktop-standalone.md)

This guide applies to the Windows x64 portable release **0.8.5.dev20**. The ZIP includes the workbench, Python, Git and its controller dependencies. Install Docker separately. Scientific images, reference data, SIF helpers and model accounts are not included. The examples below use PowerShell unless marked Linux.

## 1. Install and start Docker Desktop

Install [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/) using its supported Windows and WSL requirements. Start Docker Desktop, select **Linux containers**, and wait for the engine to be ready. The [WSL 2 backend](https://docs.docker.com/desktop/features/wsl/) is the recommended starting point for this desktop package. You do not need a separate Ubuntu distribution when using Docker from Windows.

Open a new PowerShell window:

```powershell
docker version
docker info --format '{{.OSType}}'
docker context show
```

`docker version` must show both Client and Server; `OSType` must be `linux`. A client version alone does not establish engine availability. Do not expose an unauthenticated Docker TCP socket. If several Docker contexts exist, select the intended local engine before starting BioPack; images in a different engine are not automatically shared.

If Docker was installed after BioPack started, wait for active jobs to finish, select **BioPack → Stop local service and exit**, and reopen BioPack. Closing only the window keeps the old service and its original environment alive.

## 2. Select storage and connect BioPack to Docker

Extract the complete portable ZIP. From its extracted directory:

```powershell
.\BioPack.exe --data-dir "D:\BioPack-Desktop-Data"
```

Use that same argument in a shortcut for subsequent launches. Without it, the workspace is `%LOCALAPPDATA%\BioPack`. **BioPack → Open data folder** opens the active local workspace. Its `runtime.json` selects the runtime transport. For Docker Desktop accessed from Windows, use:

```json
{"wsl_distribution": ""}
```

An absent file has the same default. The empty string means the Windows Docker CLI; Docker Desktop itself may still use WSL 2 internally. Do not set this value to `docker-desktop`. Edit an existing file only after checking its intended backend and stopping an idle service.

The following creates the file only if it does not already exist, and configures the CLI in this PowerShell session to use the same workspace:

```powershell
$dataDir = 'D:\BioPack-Desktop-Data'
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$runtimeFile = Join-Path $dataDir 'runtime.json'
if (-not (Test-Path -LiteralPath $runtimeFile)) {
    [IO.File]::WriteAllText($runtimeFile, '{"wsl_distribution":""}', [Text.UTF8Encoding]::new($false))
}
$env:BIOPACK_RUNTIME_CONFIG = $runtimeFile
Remove-Item Env:BIOPACK_WSL_DISTRO -ErrorAction SilentlyContinue
$env:BIOPACK_ENVIRONMENT_REGISTRY = Join-Path $dataDir 'environments.sqlite3'
$env:BIOPACK_BUNDLE_REGISTRY = Join-Path $dataDir 'bundles.json'
$env:BIOPACK_KNOWLEDGE_DIR = Join-Path $dataDir 'knowledge'
.\BioPack-CLI.cmd doctor --output (Join-Path $dataDir 'doctor.json')
```

Inspect `runtimes.docker.status` and `backend`. The overall doctor result can be `partial` when native Apptainer/Singularity is absent, even if Docker works. Doctor does not probe SIF helper images or validate an analysis. The CLI otherwise uses its own default settings under `~/.biopack`; it does not automatically inherit the GUI workspace. An explicitly connected older service keeps its own configuration.

BioPack's data directory and **Docker's image disk** are separate storage locations. Configure the latter in Docker Desktop using the controls for your installed backend; see [Docker storage and resource settings](https://docs.docker.com/desktop/settings-and-maintenance/settings/). Changing `--data-dir` does not relocate Docker images. Do not manually move a mounted Docker/WSL virtual disk. Place large inputs, exported image archives and reference assets on a stable drive with sufficient space. CPU and RAM required by an analysis depend on its method and data; container requests remain subject to the Docker/WSL VM limits.

## 3. Prepare the base image

From the portable directory, in the same configured PowerShell session:

```powershell
.\BioPack-CLI.cmd build --output 'D:\BioPack-Desktop-Data\setup\core-build-01'
docker image inspect biopack/core:0.1.0 --format '{{.Id}}'
```

This builds the bundled base recipe, with online dependency downloads, and writes `build.log` and `images.json`. It can take substantially longer than opening the workbench. Use a new output directory for each attempt. Check `oci.status` in `images.json`; SIF conversion may separately be `blocked` if no converter is installed. The base is a packaging prerequisite, not a validation of a selected paper or method.

The desktop's default base tag is **`biopack/core:0.1.0`**. The `0.1.0` tag names the base recipe; it is not the desktop version. Use the matching tag in an explicit Agent configuration, or choose another compatible, inspected image. The desktop example `resources/desktop-agent.api.example.yaml` matches this tag. Do not assume a tag shown in an older configuration exists in your selected Docker engine. BioPack records the actual image ID during packaging.

## 4. Configure the model and submit work

Open **Tools → Model API**. For an OpenAI-compatible provider, enter the provider's Base URL, exact model ID and your own key, save, and test the connection. A local compatible endpoint can be used if it implements the required API. For the separate **Codex CLI** option, install and sign in to that CLI first; it is not bundled. Model credentials and `connection.json` remain private to the controller. Never place them in an exported method or Docker build context.

Create a project, import the PDF/repository and its version, describe the desired workflow and inputs, and review the proposed steps. The user starts packaging and analysis. Source downloads and model calls normally require network access; container execution and its outputs have their own validation records.

## 5. Optional SIF support

Docker-only use does not require either helper. Windows does not run native Linux SIF programs directly. Choose a Docker helper locally, or transfer the exported SIF and complete method bundle to a Linux machine with Apptainer/SingularityCE.

For the helpers, the portable package contains `resources/runtime-helpers/`. Obtain these **Linux amd64** installers from their official release pages and place them at the paths shown:

| Installer destination | Version | Required SHA256 |
|---|---|---|
| `resources/runtime-helpers/sif-builder/apptainer.deb` | [Apptainer 1.5.5](https://github.com/apptainer/apptainer/releases/tag/v1.5.5) | `82a6e5ead21d3e19de522a9e0bbeb59958323e316dc9d019a128b0cc8e99d863` |
| `resources/runtime-helpers/singularity-helper/singularity.deb` | [SingularityCE 4.6.0](https://github.com/sylabs/singularity/releases/tag/v4.6.0) | `94971e1f2979d77927cc9a098362ee38aad8dc338cb6da51413d545b1bed15aa` |

Check downloads using `Get-FileHash -Algorithm SHA256 <file>`. Do not bypass a mismatch. Build in this order:

```powershell
docker build -t biopack/sif-builder:1.5.5 resources/runtime-helpers/sif-builder
docker build -t biopack/singularity-helper:4.6.0 resources/runtime-helpers/singularity-helper
docker run --rm biopack/sif-builder:1.5.5 --version
docker run --rm biopack/singularity-helper:4.6.0 --version
```

The SingularityCE helper depends on the first image. The default SIF converter is `biopack/sif-builder:1.5.5`; the workbench uses `biopack/singularity-helper:4.6.0` for SingularityCE helper execution. Conversion, helper execution and native HPC execution are distinct checks. A version command only checks installation. The supplied SingularityCE helper uses extracted vendor binaries and the non-FUSE execution path, as documented in its Dockerfile.

With a successfully exported bundle, use its generated launcher and instructions. A controller command for helper execution is:

```powershell
.\BioPack-CLI.cmd run --bundle 'D:\BioPack-methods\METHOD\bundle.json' --request 'D:\BioPack-inputs\job.json' --runtime singularity --runtime-helper biopack/singularity-helper:4.6.0 --output 'D:\BioPack-results\METHOD-attempt-01'
```

Replace the example paths with the actual bundle and validated request. For a Linux/HPC host, use its installed runtime and the exported `run.py` / `run-slurm.sh` instructions. Slurm account, partition, resources and paths are site-specific; the template is not evidence of HPC validation.

## 6. Advanced: an existing WSL Docker installation

Use this only if you already maintain Docker or SIF runtimes in a named WSL distribution. Inspect `wsl --list --verbose`, and use the exact intended name in the desktop workspace's `runtime.json`, for example:

```json
{"wsl_distribution":"Ubuntu-24.04"}
```

The current transport invokes that distribution as the Linux user **`biopack`**. That user must already exist and be able to run the selected runtime without an interactive sudo prompt. Follow the runtime's official installation and permission guidance; do not point BioPack at an arbitrary or damaged distribution. Selecting this transport can start the specified distribution during a service or runtime operation. BioPack does not create a distribution or install its engine for you.

Windows drive paths are mapped to `/mnt/<drive>/...`; UNC shares are not supported by this transport. The named distribution must see those mounts. Stop an idle BioPack service and reopen after changing the backend. No WSL transport setting is required for ordinary Windows Docker Desktop use.

## 7. Offline use and troubleshooting

A completed method delivery must include its image archive/SIF, launcher, request and interface instructions, and all required reference/model assets. On the target Docker engine, load the exported archive with `docker load --input <archive.tar>`, then follow that bundle's launcher. A saved image tag alone is not an offline delivery. The desktop ZIP does not contain the scientific images from the developer's machine.

| Symptom | Check |
|---|---|
| `docker` not found | Install Docker Desktop and open a new terminal; restart the idle BioPack service to refresh PATH. |
| Cannot connect to daemon | Start the intended engine, check `docker context show` and `docker version`; do not submit builds until Server responds. |
| Base image / helper missing | Build the matching tag in the same engine; inspect `oci.status`, build logs and image ID. |
| Doctor says `partial` | Read individual checks. Missing native SIF tools does not negate a passing Docker check. |
| WSL user/distribution error | Check `runtime.json`; native Docker Desktop normally needs an empty `wsl_distribution`. |
| Disk fills despite `--data-dir` | Check Docker's image disk, workspace, temporary space and export destination separately. |
| API works in a terminal but not the app | Save the provider/model in Model API; environment variables added later require an idle service restart. |
| An offline method tries to download | Its asset preparation is incomplete. Supply the pinned missing asset and create a new validation attempt. |

This release has actual Windows desktop/service checks and a Docker input/output transport check. Fresh scientific analyses, SIF revalidation, a clean Windows VM, Linux/macOS desktop builds and signed installers were not run for this desktop release. See the release acceptance file for the separate statuses.

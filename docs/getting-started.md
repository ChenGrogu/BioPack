# Getting started

[README](../README.md) · [简体中文](getting-started.zh-CN.md)

## Requirements

| Component | Requirement |
|---|---|
| Controller | Python 3.11 or newer; start with Python 3.11 |
| Containers | An accessible Docker daemon using Linux containers; primarily validated on Linux amd64 CPU |
| Packaging agent | A configured Chat Completions-compatible API or an already configured Codex CLI |
| SIF, optional | Apptainer/SingularityCE or a configured conversion helper |
| Network and storage | Network access for installation, sources, and assets; sufficient space for images and data |

Installing the controller does not install or start Docker. Windows can use Docker Desktop with Linux containers or a configured WSL backend. Advanced [runtime configuration](../docs/engineering-release.md) is documented in Chinese.

## Installation

### Windows

Run in PowerShell:

```powershell
git clone https://github.com/ChenGrogu/BioPack.git
cd BioPack
.\Install-BioPack.cmd
.\Start-BioPack.cmd
```

Alternatively, extract the repository ZIP and double-click the two launchers in that order. The installer creates `.venv`; the launcher opens the console through its local authenticated entry point.

### Linux

```bash
git clone https://github.com/ChenGrogu/BioPack.git
cd BioPack
bash scripts/install.sh
bash scripts/start-console.sh
```

### Manual installation

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install '.[web,agent,mcp]'
biopack catalog check
biopack doctor
biopack web --open
```

On Windows, create the environment with `python -m venv .venv`, then call `.\.venv\Scripts\python.exe` and `.\.venv\Scripts\biopack.exe` directly. No PowerShell execution-policy change is needed. `catalog check` and `doctor` check installation and runtime prerequisites; they do not run a complete scientific analysis.

## Web-console workflow

1. Open **大模型 API** (Model API). Configure your own endpoint and model, save, and test the connection; alternatively use the configured Codex CLI.
2. Prepare the default base image in the activated environment:

   ```bash
   biopack build --output artifacts/base-build
   ```

3. Open **封装新方法** (Package a method). Supply a PDF, repository or local source, specify the intended workflow and version, and provide suitable validation inputs.
4. Inspect **任务与记录** (Tasks and records) for source resolution, build logs, and individual execution checks.
5. Use a delivered workflow in **镜像库** (Method library), or prepare inputs through **我的数据** (My data).

![Submit a paper or repository](../docs/assets/screenshots/02-package.jpg)

**[Open the illustrated walkthrough →](../docs/usage-guide.md)**

Screenshots show recorded Chinese UI sessions (footer version 0.3.1). Displayed counts, sample outcomes, and model names are historical examples, not current defaults or validation totals.

Docker and SIF results are recorded separately in `artifacts/base-build/images.json`. Docker success does not imply successful SIF conversion. See [optional SIF helper setup](../runtimes/README.md). Large method images, research datasets, and model weights are not included in this source repository.

## Command-line workflow

Run from the repository root with the environment activated. PowerShell users can write multiline commands on one line.

### Package a method

The quickstart uses included synthetic fixtures and scikit-learn 1.6.1 to package Ward clustering of an existing embedding. This demonstrates packaging mechanics, not biological validation.

```bash
biopack package --sources examples/quickstart-sources.yaml \
  --config agent.config.example.yaml --output artifacts/quickstart-job
```

The configuration uses Codex. For an API, adapt `agent.api.config.example.yaml` with your endpoint and model, and provide the key through the configured environment variable. Set `base_image` to your actual image tag; the default build creates `biopack/core:0.1.0`.

For your own method, adapt the [full source example](../examples/automatic-sources.yaml). That example references additional real data you must obtain separately. Use a new job directory when changing sources or frozen inputs. To resume an interrupted, unchanged task:

```bash
biopack package --sources examples/quickstart-sources.yaml --config agent.config.example.yaml --output artifacts/quickstart-job --resume
```

### Run a delivered method

Replace `CAPABILITY` with the generated workflow directory and `request.json` with a compatible request:

```bash
biopack run --bundle artifacts/quickstart-job/methods/CAPABILITY/bundle.json --request request.json --runtime docker --output results/run-01
```

Requests specify files, checksums, data semantics, parameters, and resources. Input paths are relative to the request file; output directories should be empty. See the [request example](../examples/fixtures/cluster.json). An `.h5ad` extension alone does not establish counts, sample replication, or modality pairing.

### Deliver and run offline

```bash
biopack deliver --bundle artifacts/quickstart-job/methods/CAPABILITY/bundle.json
```

A delivery includes `bundle.json`, `interface.json`, `run.py`, instructions, image archives, required assets, and checksums. SIF is included only after successful conversion. Copy the complete package to Linux and run from its directory:

```bash
python3 run.py --request /data/request.json --output /results/run-01 --runtime docker
# With a validated SIF and compatible host:
python3 run.py --request /data/request.json --output /results/run-sif --runtime apptainer
```

The launcher requires only Python's standard library and the selected runtime, without BioPack or a model service. Host namespace, network-isolation, and resource requirements still apply.

## Troubleshooting

| Symptom | Next step |
|---|---|
| Console unavailable or unauthorized | Use `Start-BioPack.cmd` or `biopack web --open` |
| Docker unreachable | Run `biopack doctor`; check daemon, permissions, and Linux-container backend |
| Base image missing | Run `biopack build`; inspect `build.log`, `images.json`, and the configured tag |
| SIF failure | Check converter/helper and host restrictions separately from Docker |
| Input rejected | Check scale, identifiers, biological replication, pairing, and assets |
| API connects but packaging fails | Inspect source/build/validation logs; connectivity alone does not validate packaging |

## Validation and development

Existing-package execution, automatic packaging, developer repairs, and runtime checks are recorded separately. Some SIF tests use non-root Docker Linux helpers and are not direct HPC-site validation. Installation, import, or a zero exit code alone does not establish successful scientific analysis. Paper cases cover selected workflows, not entire-paper reproduction.

```bash
python -m pip install '.[test]'
python -m pytest -q
biopack catalog check
```

- [Illustrated user guide](../docs/usage-guide.md) · [中文截图指南](../docs/usage-guide.zh-CN.md)
- [Release record](../docs/release-0.8.4rc13.md) · [Capability progress](../docs/capability-completion-20261130.md)
- [Agent](../docs/agent.md) · [Console](../docs/console.md) · [Model settings](../docs/model-api.md)
- [Method library and data](../docs/method-workspace.md) · [Interfaces](../docs/core-interfaces.md)

Detailed engineering records currently include Chinese content. Report issues with software version, OS, failing step, and redacted logs; exclude keys, authenticated links, personal data, and task databases.

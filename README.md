**0.8.5.dev18:** GitHub links in all three main views; local test records archived, existing functionality retained. [Release notes](docs/release-0.8.5.dev18.md).

**2026-12-02 / 0.8.5.dev17:** Retains the clean-workbench improvements and reports stalled model calls explicitly as model timeouts. The actual PDF development attempts remain on frozen dev16. [Current release and evidence](docs/release-0.8.5.dev18.md).

**0.8.5.dev16:** Clean installed workbench retest, checked model tool arguments, notebook evidence and separate original-environment preparation. Existing methods and jobs are preserved. [Usage, real screenshots and exact validation limits](docs/release-0.8.5.dev16.md).

**Historical 0.8.5.dev12:** Fixed PDF-backed project conversations, oversized retrieval history and failed-turn retry. [Repair and verification](docs/release-0.8.5.dev12.md).

**2026-12-02 / 0.8.5.dev11:** Benchmark preparation now accepts a method list, shared input/output requirements and reference formats, proposes one interface, and queues compatible shared or separate images. Bilingual layout fixes retain form state. [Usage, screenshots and verification limits](docs/release-0.8.5.dev11.md).

**2026-12-02 / 0.8.5.dev10:** Offline retrieval over 464 catalogue methods, data-linked recommendations, shared-input benchmark preparation/export, and Docker/SIF/Slurm usage documentation. Existing PDF/free-text packaging and conversion are retained. [Usage and exact validation scope](docs/release-0.8.5.dev10.md).

**Submission-preparation checkpoint:** two new known-source workbench routes completed full-data Docker/SingularityCE-helper and standalone checks, with a separate historical delivery recovery. [Results and limits](docs/gpb-workbench-final-20261201.md). No unseen-method automatic success rate is claimed.

**Local development checkout: 0.8.5.dev18.** Both web clients default to English and provide an English/中文 switch. Language changes preserve user data and running tasks. See [current files and evidence](CURRENT.md) and [validation and installation](docs/release-0.8.5.dev18.md). The scientific case runs retain version 0.8.5.dev8.

**Development update (2026-12-01):** **0.8.5.dev5** combines the existing BioPack capabilities with the persistent project workbench, a white interface and the BioPack logo. [Run checks](docs/release-0.8.5.dev5.md) · [Real screenshots](docs/workbench-screenshots-20261201.md) · [Workbench guide](docs/workbench-guide.md).

<p align="center">
  <img src="docs/assets/biopack-logo.svg" width="380" alt="BioPack">
</p>
<p align="center">Container packaging for RNA and ATAC analysis software</p>
<p align="center">
  <a href="#installation">Installation</a> ·
  <a href="docs/usage-guide.md">User guide</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="https://github.com/ChenGrogu/BioPack/issues">Issues</a>
</p>
<p align="center">
  <strong>English</strong>　<a href="README.zh-CN.md"><img src="docs/assets/language-zh.svg" height="26" alt="简体中文"></a>
</p>

## Overview

BioPack packages RNA and ATAC analysis software into Docker and SIF containers. It uses an agent to identify implementations from papers and repositories, resolve software versions and dependencies, and generate adapters for defined input/output specifications. Each package includes the source information, execution instructions, and validation records needed to run the selected workflow.

The project covers scRNA/snRNA, scATAC, RNA+ATAC multiome, spatial RNA/ATAC, bulk RNA, and bulk ATAC. Methods can be accessed through a web interface or the command line. Compatible workflows can share an environment, and completed packages can run offline without a language model.

![BioPack architecture](docs/assets/biopack-framework.png)

<p align="center"><em>From source identification and adapter generation to container execution and method reuse.</em> <a href="docs/assets/biopack-framework.svg">SVG</a></p>

The current source is **0.8.5.dev18 (development prerelease)**. It preserves the existing packaging, data preparation, method library, CLI and REST/MCP capabilities. See the [current checks and limitations](docs/release-0.8.5.dev18.md) and the separate [scientific method evaluation records](docs/capability-completion-20261130.md).

## Installation

BioPack requires **Python ≥3.11** and **Docker with Linux containers**. Python 3.11 is recommended. Apptainer or SingularityCE is needed for direct SIF execution. Installation and container builds require network access.

Clone the repository:

```bash
git clone https://github.com/ChenGrogu/BioPack.git
cd BioPack
```

**Linux**

```bash
bash scripts/install.sh
bash scripts/start-console.sh
```

**Windows — PowerShell**

```powershell
.\Install-BioPack.cmd
.\Start-BioPack.cmd
```

The installer creates a project-local virtual environment. The launcher opens the web interface. Docker must be installed separately and accessible to the current user.

For manual installation, API configuration, WSL, and SIF setup, see [Getting started](docs/getting-started.md) and [Runtime helpers](runtimes/README.md).

## Usage

### Web interface

![BioPack English project workbench with recorded container results](docs/assets/screenshots/workbench-dev9-english/workbench-english.png)

The original console and the project view share one backend and a persistent English/Chinese preference. The screenshot shows a completed dev8 task in the dev9 English interface. [View the earlier screenshot gallery](docs/workbench-screenshots-20261201.md).

Configure a model connection, submit a paper or repository, and specify the workflow and validation inputs. The task view provides source information, build logs, and execution results. Completed methods are available in the method library; the data workspace prepares requests for compatible methods.

The [illustrated user guide](docs/usage-guide.md) uses Chinese interface labels; select 中文 to follow those labels.

<details>
<summary>View the source-submission interface</summary>

![Source submission in the BioPack web interface](docs/assets/screenshots/02-package.jpg)

Recorded interface, version 0.3.1. See the user guide for screenshot provenance and additional examples.

</details>

### Command line

Activate the environment (`source .venv/bin/activate` on Linux). On Windows, use `.\.venv\Scripts\biopack.exe` in place of `biopack`.

Build the base image, then package the example method:

```bash
biopack build --output artifacts/base-build
biopack package --sources examples/quickstart-sources.yaml --config agent.config.example.yaml --output artifacts/quickstart-job
```

This example uses scikit-learn 1.6.1 and bundled synthetic inputs for Ward clustering. The default agent configuration uses an existing Codex CLI setup. For an API connection, use the [API configuration example](agent.api.config.example.yaml), supply credentials through the specified environment variable, and set `base_image` to the built tag (`biopack/core:0.1.0`). SIF export requires a configured converter or helper.

Run a completed package:

```bash
biopack run --bundle path/to/bundle.json --request path/to/request.json --runtime docker --output results/run-01
```

Input paths are resolved relative to the request file. The output directory must be empty. See the [request example](examples/fixtures/cluster.json) for input metadata, parameters, and resource settings.

### Standalone execution

Copy the complete delivery directory, including its images and assets, to the target machine. From that directory, run:

```bash
python3 run.py --request /data/request.json --output /results/run-01 --runtime docker
```

For an available SIF image, select `--runtime apptainer` or `--runtime singularity`. The standalone launcher requires Python and the selected container runtime; BioPack and a model connection are not required. Image archives, research data, and model weights are distributed separately from this source repository.

## Documentation

| Topic | Reference |
|---|---|
| Installation, configuration, and troubleshooting | [Getting started](docs/getting-started.md) |
| Web interface | [Illustrated guide](docs/usage-guide.md) · [中文指南](docs/usage-guide.zh-CN.md) |
| Packaging and delivery | [Agent documentation](docs/agent.md) |
| Inputs and outputs | [Interfaces](docs/core-interfaces.md) · [Output specifications](docs/output-semantics.md) |
| Method library and data preparation | [Method workspace](docs/method-workspace.md) |
| Versions and evaluation | [Release record](docs/release-0.8.4rc13.md) · [Delivery status](docs/delivery-status.md) |

The quickstart and illustrated guide are available in English and Chinese; detailed engineering notes are primarily in Chinese. Validation is reported for individual method versions, workflows, inputs, and runtimes. Some SIF checks use Docker-based Linux helpers rather than independent HPC hosts.

## Development

```bash
python -m pip install '.[test]'
python -m pytest -q
biopack catalog check
```

Please use [GitHub Issues](https://github.com/ChenGrogu/BioPack/issues) for bug reports and feature requests. Include the BioPack version, operating system, command or workflow, and relevant logs, with credentials and private data removed.

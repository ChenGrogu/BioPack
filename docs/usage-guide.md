# BioPack: illustrated walkthrough

[English](usage-guide.md) · [简体中文](usage-guide.zh-CN.md) · [README](../README.md)

These unmodified screenshots come from recorded Chinese UI sessions (footer version 0.3.1). Menu names identify the workflow; counts and sample results are historical examples. The Tangram data example uses synthetic fixtures, not a biological validation dataset.

## 1. Configure the packaging model

Open **大模型 API**. Choose your API connection or configured Codex CLI. For an API, enter the URL, model identifier and your own key; select **保存并用于新任务** (save for new tasks), then test the connection. The screenshot shows Codex mode, which uses its existing login.

![Model configuration](assets/screenshots/01-model.jpg)

Already delivered analysis images do not require a model. Prepare the base image as described in the README before packaging.

## 2. Submit a paper or repository

Open **封装新方法**, upload a PDF or enter a repository URL and tag/commit. Describe the workflow, input and target environment. Check the remaining form and validation inputs before submission.

![Source submission](assets/screenshots/02-package.jpg)

Use **任务与记录** (Tasks and records) to follow source resolution, builds and checks. A task can deliver some workflows while others remain blocked.

## 3. Choose a delivered workflow

Open **镜像库**, search for a method, select a workflow and inspect input requirements, versions and validation status. Download its instructions or delivery bundle where available.

![Method library](assets/screenshots/03-library.jpg)

Chips labeled **文档** describe upstream functionality, which is not necessarily runnable through BioPack. Check the selected workflow's status before execution.

## 4. Prepare and run data

Open **我的数据** and upload h5ad, CSV or TSV plus matching metadata. Confirm orientation, layer, identifiers and data meaning from the source. Select **转换并匹配方法** to prepare a conversion and find compatible installed methods.

Assign input roles, set parameters and choose **校验并生成标准请求**. After successful validation, select **使用这些数据运行 Docker** or download the request for command-line use.

<details>
<summary>Show the complete data-preparation and execution screen</summary>

![Input preparation, matching, validation and execution](assets/screenshots/04-data.jpg)

</details>

Conversion preserves provenance; it does not establish missing scientific facts. Counts, normalized expression, predicted expression, biological replication and modality pairing are distinct requirements.

## 5. Inspect outputs and export

Review execution and output checks individually. Run a delivered bundle with `biopack run`, or copy it with all assets and image archives to another machine and use `run.py`. See [CLI and offline instructions](../README.md#command-line-workflow).

[Screenshot provenance and checksums](assets/screenshots/provenance.json).

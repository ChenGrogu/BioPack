# Preparing original environments and standard interfaces

BioPack keeps the existing package, run, method library, data conversion, benchmark preparation, REST and MCP entry points. The project workbench adds three focused views: **Conversation**, **Prepare & build**, and **Run & results**. Uploaded materials stay in the project. Changing language or reconnecting does not submit a task.

Select a paper or pinned repository in the left column, describe the main workflow in natural language, and choose:

- **Discover sources & interfaces**: inspect pinned source code, README and notebook source cells; record compatible interfaces and missing conditions. Notebook outputs and widgets are not evidence of a new execution.
- **Build original environment**: prepare the author's software independently of an unresolved standard interface. Installation commands run in Docker. Offline import/version checks, OCI export and SIF conversion are recorded separately. This path does not register an interchangeable, scientifically validated method.
- **Submit packaging**: use the existing full standard-interface adaptation, input checks, build and output validation workflow. Unsupported scientific prerequisites still require an explicit new definition; frozen definitions are not modified.

The model proposes tools; the user starts them. Each submission has an idempotency key and a persistent job ID. Use a new attempt linked to the previous job after changing the controller, recipe or conditions. Old failures remain visible.

## Original-environment delivery

```sh
biopack environment-build --sources sources.yaml --goal "Prepare the author's main CPU workflows for offline use" --config agent.config.yaml --output attempts/native-01
```

The REST/MCP workbench tool is `environment_build`, with the same project `source_refs`, `goal`, optional `previous_job_id` and interface fields as packaging. Multiple source repositories may form one environment when their requirements are compatible; the model must document grouping and unresolved requirements. Native environments are not automatically substituted for existing validated bundles.

Deliveries include the installation recipe, pinned source hashes, real image identity, offline installation logs, measured software inventory where available, `USAGE.md`, a native request example, Docker archive and SIF conversion receipt. Docker caches may be reused; this is not a cold-build claim. SIF existence does not imply Apptainer or SingularityCE execution passed. Slurm examples are templates, not measured cluster jobs.

Custom pip indexes and wheel pages are explicit recipe fields, for example a CPU-specific PyTorch index. Invalid evidence quotes and unavailable installation combinations return precise feedback to the planner. Every rejected plan and each build repair remain separate files; installation repair cannot change the declared original workflow. Offline probes also verify that original source files still match the frozen snapshot. This is compatibility repair, not a claim that every source can be installed automatically.

Use `describe` for documented main workflows, or `run-native --request /inputs/native-request.json --output /outputs` inside the environment. Native requests contain `workflow_id`, `inputs` and scalar `parameters` from that workflow's description. They call original argv without a shell. A zero exit writes **executed_unvalidated**: output semantics and scientific fidelity have not thereby passed. Standard-interface execution remains `biotool run` on a qualified method bundle.

Missing pretrained weights can block prediction while leaving installation or from-scratch training possible. The launcher does not fabricate weights, shorten training, substitute algorithms or silently convert expression scales. Original input paths must be mounted read-only below `/inputs` or `/assets`; outputs use `/outputs` and temporary work uses `/work`. Docker checks run without networking and without host credentials. Native SIF runtime network isolation must follow the site's policy.

## New explicit file types

Declarative interfaces can use `rna_counts_csv`, `rna_counts_tsv`, `spatial_rna_counts_csv`, `spatial_rna_log2_csv`, and `model_bundle`, in addition to existing h5ad types. Each interface uses its own new ID; existing IDs and definitions are unchanged.

RNA tables declare every feature and metadata column, a unique object ID column, sample ID column, feature namespace/version, species, scale and normalization provenance. Spatial tables additionally declare observed coordinate columns, coordinate system and unit. These tables are observations × features. Counts are nonnegative integers; log2 values are never relabelled as counts. The validator streams rows and retains identities/metadata, avoiding a second full expression matrix in controller memory. This checks declared semantics and content consistency; it cannot prove biological provenance from numeric values alone.

A model bundle is a ZIP with `manifest.json`, a checkpoint and configuration. Manifest fields are `version` (`1.0.0`), `model_id`, `model_version`, `source_revision`, `feature_namespace`, `feature_version`, `species`, `scale`, ordered unique `features`, and `files` (each has `path`, `sha256`, `role`). All archive files must be inventoried, paths must stay inside the archive, and hashes must match. The controller does not deserialize checkpoints. The method must still verify algorithm/model compatibility inside its container.

Table outputs declare typed fields, object order and units; model outputs declare the ordered feature axis and `model_artifact` unit. Explicit user validation requests are required for these formats. BioPack does not synthesize pretrained weights or claim scientific validation from structural fixtures.

## Current limits

- These reusable readers do not cover every possible file type or scientific prerequisite. Unsupported meanings remain explicit gaps.
- Native environment installation is an additional route; it does not automatically finish a missing scientific interface or independently validate every documented workflow.
- CPU compatibility must be established by actual execution, not inferred solely from a CUDA installation example.
- Existing R/Python/CLI standard adapters remain available. A native environment needs Python for the small standard-library launcher; original R algorithms still run in R.
- Known-source development checks do not increase the manuscript's unseen-method success-rate denominator.

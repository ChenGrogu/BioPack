# Architecture and extension boundaries

## Persistent project workbench (0.8.5.dev1)

An additive project/session/record/tool-call layer sits above the existing queue and adapters. Immutable record revisions distinguish user requirements, source evidence, model inference and recorded execution facts. A SQLite transaction reserves each idempotent long tool call and its job ID before preparation. Reconnection reads existing state; uncertain interrupted work is never automatically resubmitted. Project scope is checked at tool boundaries, not delegated to the model. This is local single-operator context isolation, not tenant authentication.

The optional Electron client attaches to the independent Python service, with no backend ownership and no renderer Node integration. Existing source discovery, interface matching, adapter generation, runtime transport and validation stay separate. [Implementation decisions](workbench-plan-20261130.md), [API and usage](workbench-guide.md), [measured acceptance](workbench-delivery-20261130.md).

## Version-aware RAG + lightweight relationships + executable contracts

The architecture is defined in [framework.yaml](framework.yaml), with an editable [publication framework figure](../figures/framework/biopack_framework_en.svg) and [bilingual figure legend](../figures/framework/caption.md). Source-to-module mappings in the figure are verified by the rendering script. This schematic describes software responsibilities; it does not assert successful execution for every contract or runtime.

`packaging/evidence.py` retrieves captured evidence within a pinned version and records a per-job SQLite graph. RAG supplies source-grounded context to the LLM; `packaging/contracts.py` compiles explicit input/parameter/output mappings, checks literal grounding and semantic conflicts, freezes plans and invokes registered real-data validators. The graph records typed relationships between sources, capabilities, contracts, assets, environments and actual run/image receipts. It is a provenance store, not a trained graph model or an automatic scientific proof engine. The installed-environment index is a separate persistent registry. No cross-job graph reasoning or embedding retrieval is claimed.

`biopack relations --job JOB --node capability:CAPABILITY --depth 2` exposes a bounded, read-only neighborhood, with an authenticated `/api/jobs/{id}/relations` endpoint. New graph receipts carry a checksum; legacy graphs remain readable with explicitly unrecorded graph integrity. These checks detect accidental changes and do not provide authenticated signatures. The caller still distinguishes `proposes_contract`, `requires_asset` and `has_validation_record`; a connected asset is not automatically a verified asset.

The catalogue defines scientific interfaces before adapters. The initial 40 families live under task_specs; shared descriptors live under data_types. Each contract names its input/output validator. The general execution engine loads registry entries and validators, stages read-only inputs/assets, starts the selected runtime and collects validated results. It has no method-name dispatch.

biopack/packaging implements the agent: source snapshots, PDF extraction, file selection, literal-evidence checks, contract matching, dependency plans, generated adapters, isolated build contexts, real test execution and bounded repair. The model receives source evidence and frozen contract schemas, not reference outputs. Generated files cannot replace trusted controller/validator paths. Source-specific logic is confined to generated adapters; installation and analysis code execute in containers.

Model outputs are proposals. Successful source discovery, contract matching, compilation, interface execution, original-method fidelity and each runtime have separate states. Current image builders reuse a verified Python 3.11 scientific base. Non-compatible environments are blocked instead of silently switching algorithms. Dependency conflict detection is conservative and uses separate images; minimum-image optimization is not claimed.

`classify` defaults to the model-based evidence pipeline; `--engine rules` retains the earlier AST/reviewed-signature prototype for regression. Generation is real, but current recorded cases are development integrations rather than frozen publication holdouts. Budget, prompt, response, source, image and test receipts are preserved; costs absent from provider responses remain null.

To add a method, register or generate an adapter and bind it to an exact contract, original entry/version and assets; exercise independent reference and same-request tests. To add a task, write schemas/spec/validators/examples and register its spec in taxonomy/extensions.json. Extensions cannot replace an existing contract ID. The RNA-only `gene_identifier_mapping/bijective_counts@0.1.0` example under extensions and biopack/gene_mapping.py is executed through the same scheduler. It is a project reference implementation, not a newly packaged external method.

Workflow nodes retain their own contract and environment. Connections replace only paths/checksums; the downstream descriptor and file metadata must already agree. No implicit log transform, gene-activity-to-RNA relabel, peak-space concatenation or inferred biological pairing is introduced by the scheduler.

Docker enforces no network, non-root user, read-only rootfs, dropped capabilities and CPU/memory limits. Native Linux SIF commands require corresponding platform permissions. On this Windows development host, non-root Docker helpers run actual Apptainer/SingularityCE against native SIF files. This is explicitly nested-runtime evidence, not bare-metal HPC evidence. Delivered analysis images have fixed code and do not need an LLM.

EDAM mappings remain null where not independently verified. The user-approved scope includes scRNA, scATAC, spatial RNA/ATAC, RNA+ATAC multiome, bulk RNA and bulk ATAC. ChIP/CUT&Tag and unrelated omics remain outside this delivery. Scientific completeness gaps and all failed attempts remain in acceptance.json.

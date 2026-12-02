# BioPack 0.8.5.dev10 — method retrieval and shared-input preparation

This development increment preserves the existing project workbench, paper/PDF and
repository submission, free-text environment requirements, data conversion, method
library, queue, CLI and MCP interfaces. Existing jobs and method bundles are unchanged.
It does not add methods to the GPB study or change its scientific results.

## What changed

The **Local method index** searches the existing 464-method catalogue offline using
sparse TF–IDF vectors, bilingual task terms and exact method names. These are lexical
vectors, not a neural embedding model. Catalogue metadata is dated 24 November 2026;
a listed version is not assumed to be the version used in a paper. Results link to
the recorded repository, paper and documentation, and can be sent to the existing
natural-language/PDF packaging form as references. Only a user submission starts
packaging. Captured source evidence and actual version checks remain authoritative.

The shipped evidence seed covers dependencies/environments for **5 of 464 methods**
(Scanpy, Seurat, Signac, Tangram and deepTools2). Other dependencies are explicitly
uncollected. Literal dependencies parsed from pinned source files and packages
observed in a measured image are labelled separately. An installed package is not
automatically a requirement of every method in that image. New packaging source
snapshots and the existing environment registry can enrich the index. Retrieval
does not establish installation, input compatibility or scientific validity.

**My data** retains the existing h5ad/CSV/TSV conversion and ID/scale checks. It now
shows catalogue recommendations and can pass a validated request to **Benchmark
preparation**. It never manufactures counts, biological replicates, coordinates or
measured pairing. This release also fixes a pre-existing translated form fragment
that broke the matrix-axis selector. English and 中文 remain available; catalogue
descriptions and evidence retain their source language.

**Benchmark preparation** selects at least two delivered method versions. It checks
their frozen input/output definitions, current executable schemas and scientific
rules, validates the same request bytes against every method, and exports the
requests, data, definitions, hashes and a standalone sequential runner. Known
documentation-only additions to old definitions are distinguished from schema or
scientific-rule changes. Missing frozen schemas, differing output meanings and
changed inputs are rejected. Preparation is recorded separately from analysis.
An interrupted submission is queried by its persistent ID; reconnection does not
repeat a build or analysis. Reusing an ID with changed inputs is rejected.

The export references existing full bundles; it does not duplicate their images.
The runner passes each explicit bundle filename, allowing several methods to share
one image. Methods with different interfaces need qualified adapters before they
can join a prepared set. The module does not automatically transform incompatible
scientific inputs or generate benchmark scores/rankings.

New deliveries include **INPUT_OUTPUT.md**, expanded
**input-output-specification.json**, Docker/Apptainer/Singularity instructions and
**run-slurm.sh**. Existing library usage guides display the Slurm template without
rewriting old bundles. The template accepts the exact bundle JSON filename and
checks CPU/memory allocation against the unchanged request. Site modules,
partition/account and GPU allocation remain operator responsibilities. Slurm/HPC
execution was **not run** in this release.

## Use

Windows source checkout: double-click `Start-Research-Preparation.cmd` for a separate
dev10 workbench on port 8800. `scripts/start-research-preparation.ps1 -Port 8801`
selects a different port. The existing default launcher and services remain available.

Install the wheel with Python 3.11 in a fresh environment, then choose an unused port
and a separate state directory. Keep the connection file private.

```bash
python3 -m venv biopack-env
biopack-env/bin/python -m pip install "./biopack_rna_atac-0.8.5.dev10-py3-none-any.whl[web,agent,mcp]"
biopack-env/bin/biopack web --port 8800 --state-dir ./biopack-state --connection-file ./connection.json --open
```

In the console, choose **Local method index**, **My data**, or **Benchmark
preparation**. The same links are available from the project workbench. Natural
language plus PDF remains under **Package a method**. Existing API/model settings
and submitted tasks are not imported into the new state directory automatically.
Model calls are not needed for local retrieval or input preparation.

CLI examples (use the web state's `knowledge` directory to share its index):

```bash
biopack knowledge index --root ./biopack-state/knowledge
biopack knowledge search --root ./biopack-state/knowledge --domain scrna --query "cell annotation reference"
biopack knowledge ingest --root ./biopack-state/knowledge --sources /path/to/pinned/sources.json
biopack knowledge refresh --root ./biopack-state/knowledge
```

Index snapshots are addressed by the catalogue/evidence content hash. Files include
JSON documents, a vocabulary/IDF table and a sparse NPZ matrix; no pickle or external
embedding service is required. Old snapshots remain available. `ingest` reads an
already resolved `sources.json`, not an arbitrary shell recipe or unpinned URL.

For a downloaded preparation ZIP, obtain the referenced full method deliveries,
extract the ZIP and read its README. On Linux with Python 3.11 and Docker:

```bash
python3 run-benchmark.py --runtime docker --output /results/comparison-01 \
  --bundle FIRST_ENTRY_ID=/deliveries/first/method.bundle.json \
  --bundle SECOND_ENTRY_ID=/deliveries/second/method.bundle.json
```

Use the exact entry IDs in `preparation.json`. The output directory must be new.
The runner needs no installed BioPack package or LLM. It records failed as well as
successful executions; output-interface validation does not imply agreement with
an independently run original method.

## Verification and limits

- Full engineering suite: **1,025 passed, 2 skipped**. Initial regression failures
  from the new optional discovery keyword were fixed without changing assertions.
- Nine new failure/functional checks cover retrieval persistence, evidence versions,
  measured inventories, frozen interfaces, identical requests, replay, tampering,
  authentication, scientific recommendation gates and generated documentation.
- Real Chromium interaction: **16 checks passed** on the final page, including
  language switching, existing data conversion, recommendation, method selection,
  export and reload. These interactions submitted no scientific jobs or model calls.
- A clean wheel installation verified **755 installed package files** against the
  wheel and passed catalogue, authentication, index seed and documentation checks
  outside the checkout. A first D:-drive interpreter was denied execution; the
  independent environment was installed on E:. An initial check script's Windows
  text decoding failure was fixed with explicit UTF-8 and retained as a failed check.
- A browser export ran with an independent Linux Python interpreter **without
  BioPack installed**, using existing Docker 29.1.3 images. PyDESeq2 0.5.2 and edgeR
  4.4.2 each passed actual analysis and the unchanged output validator on the same
  frozen Bottomly input: **21 biological samples × 9,542 genes**, unchanged design,
  contrast and request. The final runner invocation took **21.823 seconds**; individual
  launcher times were **15.141** and **6.326 seconds**. These endpoints include launcher
  work and cached containers; they are not fit-only times, cold builds or speed rankings.
- No new adapter, original-method comparison, SIF execution or automatic onboarding
  success is claimed. Prior scientific evidence retains its original version.
  Model-assisted packaging with the new retrieval context was not replayed end to
  end; source discovery integration is covered by engineering checks.
- WSL could not access D: during the first standalone attempt. Its failure is retained.
  A checksum-verified copy of the exact existing bundle was run from E:, without
  restarting WSL or modifying the runtime. Windows-side D: storage remained usable.
- Wheel build attempts include an unavailable `pip` in the project environment and
  a cancelled root-tree build; the successful wheel was built from a clean source
  staging directory using the existing uv installation.

See [the acceptance receipt](../results/research-preparation-20261202/acceptance.json)
for installation, catalogue checks, source preservation, all attempts and file hashes.
Screenshots are engineering evidence, not new manuscript main figures.

![Shared-input preparation](assets/screenshots/research-preparation-20261202/benchmark-preparation-english.png)

![Local method index](assets/screenshots/research-preparation-20261202/method-index-english.png)

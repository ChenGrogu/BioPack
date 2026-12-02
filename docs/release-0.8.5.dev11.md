# BioPack 0.8.5.dev11 — benchmark method environments

The main Benchmark preparation form now starts with the methods a researcher
wants to compare, rather than requiring existing delivered images. The previous
same-request check for existing images remains in a collapsed section below it.
The project workbench, PDF/free-text packaging, data conversion, library, CLI,
MCP and background queue remain available.

## Use the new workflow

1. Run `Start-Research-Preparation.cmd`, then open **Benchmark preparation**.
2. Enter one method per line. Names are looked up in the local method index.
   For precise source selection use `name | repository URL | commit or tag`.
   GitHub and official Bioconductor Git roots are accepted. Missing or ambiguous
   references remain visible; supply their repositories before building the set.
   An unspecified revision is resolved to a real commit during source capture;
   the catalogue's latest version is not treated as a paper version.
3. Describe the shared analysis goal, input and output. Optionally upload h5ad,
   CSV, TSV or JSON as a **format reference**, and method PDFs as source evidence.
   A reference format is distinct from the full input used for execution checks.
4. Choose an existing interface, or leave the choice to the configured LLM.
   The latter returns an existing interface, a compiled custom definition, or a
   request for missing scientific metadata. Inspect the proposed specification.
   Advanced settings also accept the existing custom-interface configuration JSON
   and actual standard requests/data for validation.
5. Click **Confirm the interface and build images**. Only this action starts
   packaging. Record numbers survive refresh and reconnect; repeated submission
   of the same preparation cannot create another build. The page links to each
   task and supports cancellation. Changing requirements creates a new preparation.
6. Inspect actual deliveries, then **Export images and usage instructions**.
   The TAR contains `method-set.json`, one copy of each exported image artifact,
   separate method bundles, independent launchers, input/output specifications,
   instructions and editable Slurm scripts. Extract using `tar -xf` on Linux;
   internal hard links let unchanged method bundles share the image bytes.
   Failed or undelivered requested methods remain in the manifest.

Illustrative source syntax (these revisions are user choices, not this release's
claim of new validation):

```text
Scanpy | https://github.com/scverse/scanpy | 1.10.4
edgeR | https://git.bioconductor.org/packages/edgeR | RELEASE_3_20
```

Use the exact release/commit needed by the study. A release branch is frozen to
the fetched commit and does not by itself specify an exact installed package pin.

## Grouping and interfaces

Local sparse TF–IDF retrieval supplies source and versioned dependency leads.
The index still contains 464 catalogue methods, with dependency seed evidence
for 5 methods; it is not a validated inventory of 464 runnable environments.
Actual source capture, capability assessment and dependency analysis follow it.

Benchmark builds explicitly opt into cross-repository image sharing. Candidates
must share the exact interface, Python/GPU prerequisites and nonconflicting
declared constraints. Generated pins, installation commands and supporting files
are checked again. Every method in a shared image must pass execution/output
checks. A failed combined environment is recorded before isolated attempts begin.
The final effective R library and system package versions are also checked after
the combined installation; a successful Python dependency check cannot substitute
for these checks.
Host/runtime failures are not disguised as dependency conflicts. Ordinary paper
packaging retains its previous sharing policy.

Sharing is conservative, not a claim of the globally smallest image set. Each
build submission holds up to eight repositories; longer lists become several
jobs, and sharing is evaluated within those jobs. Missing assets, unsupported
inputs and incompatible output meanings remain explicit limitations. Different
scientific outputs cannot become interchangeable by renaming a file or relaxing
the common checks. Draft interfaces retain their draft lifecycle.

## Language layout

The interface defaults to English with an English/中文 switch. Invalid option
markup and nested translation styling were corrected. Navigation remains readable
on narrow screens, action rows wrap, and long identifiers stay within their panels.
Switching language preserves typed values, file selections, checkboxes and the
selected interface. Background tasks are independent of the browser language.

## Verification and limits

- Full software regression: **1,033 passed, 2 skipped**. The catalogue integrity
  check passed. These are engineering checks, not scientific success counts.
- Actual Chromium: **298 layout checks** across 11 views and 3 widths, plus
  **19 method-set checks** covering language state, source matching, explicit
  submission, reconnect, duplicate submission and cancellation. Review workers
  were disabled, so this browser test is not container execution evidence.
- Independent wheel: **763 installed files** checked against the wheel, with
  resource lookup, authentication and method-set APIs outside the checkout.
- Actual shared-image engineering: new OCI build from a frozen, already installed
  base; unchanged edgeR **4.4.2** and PyDESeq2 **0.5.2** adapters, full existing
  Bottomly input (**21 samples × 9,542 genes**). Both methods passed Docker,
  SingularityCE **helper**, and independent exported Docker launcher checks.
  All six analyses used the same request bytes. The exported image set contains
  one OCI archive and one SIF, not one copy per method.
- This container check used developer-authored dispatch wrappers and a reused
  base. It is neither a cold build nor an unseen-method autonomous packaging
  result. Independent original-method comparisons were not repeated. Direct
  host SingularityCE, Apptainer execution and Slurm/HPC remain untested here.
- Two preceding engineering attempts failed in the test harness (incorrect base
  image reference, then quoting in a version probe). Their receipts remain saved.
  The successful third attempt is separate and retains its source/input hashes.
- Live Codex interface planning: the first request returned `needs_information`
  because donor/source-subject identity was unspecified. A separate request with
  the frozen real reference format selected
  `differential_expression/bulk_design_counts@1.0.0`. Neither proposal started a
  build automatically. These were interface-planning checks, separate from the
  developer-authored container exercise. The configured Codex CLI default was
  used; an exact returned model version and monetary cost were not collected.
- A subsequent controller check interrogated the actual shared image: the
  declared edgeR 4.4.2 requirement passed, and a deliberately wrong 4.0.2
  requirement raised a sharing conflict. This added gate has its own source hash
  and receipt; the earlier build history was not rewritten.

The detailed receipt is `results/benchmark-method-set-20261202/acceptance.json`.
Real screenshots are in `docs/assets/screenshots/benchmark-method-set-20261202/`.
The manuscript's 14 workflow results and selected paper routes are unchanged.
This increment does not add a scientific success-rate denominator.

## REST integration

Authenticated endpoints are `POST/GET /api/benchmark-studies`,
`GET /api/benchmark-studies/{id}`, `POST .../{id}/build`,
`POST .../{id}/cancel`, and `GET .../{id}/export`.
The creation body includes `request_id`, `methods`, `goal`, input/output
descriptions, optional interface configuration and uploaded file IDs. Reuse the
same request ID only for a retry of the identical creation body. Old
`/api/benchmarks` endpoints continue to provide the existing-image preflight.

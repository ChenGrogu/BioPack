# BioPack 0.8.5.dev6 — workbench entry validation candidate

2026-12-01. This development candidate starts from the verified 0.8.5.dev5 source archive and published commit `236f78d7f69667ce2eb1ea933892d93f264da5e2`.

The project form now exposes the existing custom input/output specification and environment reuse policy. Input checks can use the same explicit specification before a method is packaged. The upload transport accepts the historical route's unchanged 3,600-second analysis request; values outside 1–3,600 seconds remain rejected. No scientific parameters, adapters, acceptance thresholds, packaging implementation or runtime transport were changed. Model suggestions still require explicit user execution.

Software checks: 1,008 passed and 2 skipped in the default suite; 44 targeted checks passed. An independent wheel installation passed, including catalogue integrity and new/legacy API access. All 95 catalogue profiles retain their existing lifecycle state (0 fully validated profiles). These are software checks, not source-to-image or scientific analysis results.

The first wheel build failed before producing a wheel because the build environment executable on D: was denied access; a separate build used the existing E: dependency cache and a clean C: installation. Both attempt logs are retained. The verified wheel is `biopack_rna_atac-0.8.5.dev6-py3-none-any.whl`, SHA256 `9f69aeee164bb2e4d9d750ee39543baba487409d09935c22cd35f2b10f4d034d`.

The planned workbench source-to-image checks cover only the existing recent edgeR and historical Scanpy/Harmony routes. Their new scientific results are not yet available at this candidate checkpoint. Existing 0.8.4rc16 scientific evidence and 0.8.5.dev5 reuse checks remain separately attributed.

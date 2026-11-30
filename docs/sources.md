# Definition and implementation sources

All exact EDAM identifiers are intentionally null until independently verified. User requirements dated 2026-11-23 define project scope and acceptance; external documents inform individual interfaces without expanding that scope.

- Open Problems API design: https://www.openproblems.bio/documentation/create_task/design-api/ — define common inputs/outputs before components.
- Signac API: https://stuartlab.org/signac/reference/ — separate region counting, peak calling, TF-IDF, SVD and ATAC QC.
- Single-cell sample-level differential analysis: https://www.sc-best-practices.org/conditions/differential-gene-expression/ — biological replicates and pseudobulk distinction.
- MultiVI paired/unpaired modes: https://docs.scvi-tools.org/en/stable/tutorials/notebooks/multimodal/MultiVI_tutorial.html — design reference only; MultiVI not adapted or executed.
- Scanpy preprocessing: https://scanpy.readthedocs.io/en/stable/api/preprocessing.html — actual adapter versions pinned to 1.11.2, not whatever stable currently resolves to.
- scikit-learn TruncatedSVD: https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.TruncatedSVD.html — actual adapter version 1.6.1.
- PyDESeq2 usage: https://pydeseq2.readthedocs.io/en/stable/auto_examples/plot_minimal_pydeseq2_pipeline.html — actual adapter version 0.5.2.
- pasilla example/source: https://pydeseq2.readthedocs.io/en/latest/auto_examples/plot_pasilla.html ; source commit 3c91e8df8add3549129e46b7a7a078fda4e2755a in bioc/pasilla.
- PBMC raw counts: https://zenodo.org/records/3948150 — versioned published source; original and subset checksums in artifacts/input provenance.
- edgeR: https://bioconductor.org/packages/release/bioc/html/edgeR.html ; pinned Debian package https://packages.debian.org/trixie/r-bioc-edger version 4.4.2+dfsg-1.
- Apptainer execution flags: https://apptainer.org/docs/user/latest/cli/apptainer_exec.html ; SingularityCE: https://docs.sylabs.io/guides/latest/user-guide/cli/singularity_exec.html — native SIF execution passed inside non-root Docker Linux helpers, versions 1.5.5 and 4.6.0 respectively; bare-metal/HPC not_run.

Initial fixed adapters were authored during development. The Ward/PCA adapters in artifacts/agent-run-03 were model-generated and repaired without manual adapter edits, from scikit-learn commit f159b78dc59f250cdde8fe391a21f0bc871960ad and the official JMLR paper. Their installed entrypoint source hashes match the captured repository files. These are development integrations, not independent holdout evidence. Source package version, dependency locks, snapshots, adapter hashes, image IDs and runtime records should be considered together.

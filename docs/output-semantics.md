# Core results and draft limitations

All executions write result.json, provenance.json and logs/. Status `passed` means the specific adapter execution passed its current checks. It does not promote a draft contract or prove accuracy. All profiles currently remain draft pending the full review requested by the project brief.

| Output | Physical fields and semantics |
|---|---|
| cell_quality | TSV in input cell order; total_counts nonnegative integer molecules, n_genes nonnegative integer detected genes, keep boolean. No mitochondrial score without explicit annotation. |
| annotations | TSV in query order; label from reference label vocabulary, assignment_status assigned/unassigned, score nullable, score_kind not_available when null. No calibrated-probability claim for either baseline classifier. |
| expression | h5ad observations × genes; X is natural log1p of counts scaled to target_sum; original counts do not survive as X. Transformation recorded in uns.biopack and provenance. |
| accessibility | h5ad observations × regions; TF-IDF uses TF=count/cell total, IDF=ln(1+n/df). Empty cells rejected, empty regions have zero weight. No RNA interpretation. |
| embedding | h5ad observations × components; finite real coordinates; input object order retained. Components are latent axes, not genes, regions, corrected counts or probabilities. |
| clusters | TSV object_id and cluster strings in input order. Cluster numbers have no ordinal meaning. |
| selected_features | TSV in input feature order; score is Scanpy Seurat-flavor normalized dispersion, rank ascending by decreasing score with stable ties, selected boolean. Nonfinite dispersion filled with zero by declared wrapper policy. |
| region_counts | h5ad cells × fixed regions, X and layers/counts raw integer fragment overlaps; each collapsed fragment counts once per overlapping region. Multiplicity is not counted as extra fragments. |
| regions | Headerless BED5, 0-based half-open, merged overlapping intervals only; stable assembly:chrom:start-end ID, comma-separated original region IDs. Adjacent nonoverlapping intervals remain separate. |
| atac_quality | TSV cells in supplied order; n_fragments counts collapsed records; frip is proportion overlapping any supplied region, bounded [0,1]. For a zero denominator, frip=0 and n_fragments=0. Only call it FRiP biologically when the provided regions are actual peaks. No TSS enrichment or inferred length distribution output. |
| pseudobulk_counts | h5ad groups × original genes; sum of selected raw layer; obs includes sample_id, donor_id, condition, cell_type, n_cells. uns/source_mapping maps retained cell IDs; uns/excluded_cells records excluded cells. A pseudobulk sample is not automatically an independent donor. |
| differential_features | TSV original feature order; effect is numerator/denominator log2 fold change. statistic is method-specific: PyDESeq2 Wald score or edgeR quasi-likelihood F statistic; do not compare those magnitudes as one scale. The edgeR test/normalization and adjustment scope are recorded in provenance. pvalue/padj are in [0,1] or missing with filtered_or_unestimable status. BH adjustment follows each original method's tested feature scope. The original bulk_counts profile uses a condition-only independent-sample design; repeated donors or varying batch are rejected there. Separately versioned paired and additive-design profiles retain their own documented prerequisites. |
| enrichment | TSV terms lexical order, nonempty intersections with explicit background. overlap/set_size integer cardinalities, genes comma-separated contributing IDs. Hypergeometric upper tail with BH over all tested terms. Empty target intersection is allowed and has p=1. |

P1 core fields are recorded per profile. Their types, numerical ranges, missingness and statistical models require task-specific review before lifecycle promotion. A non-null structural schema is not evidence of completed content validation. Do not use draft P1 output schemas to accept arbitrary method output.

Known gaps: complete output scientific-metadata validation, per-profile field schemas, large-fragment streaming/index queries, calibrated classification confidence, repeated-measure models, complete joint-embedding validator, and pseudobulk-to-DE automated edge conversion. No performance claims are made from the small fixtures.


## Explicit fields for the fixed full-data interfaces

The following specifies the already implemented public output rules. It does not change a validator, a scientific objective, a reference result or a comparison tolerance. These definitions must be given equally to every packaging arm.

All core descriptors use a path relative to the result directory (for example `core.tsv` or `embedding.h5ad`), plus the exact `format`, `semantic_type` and whole-file SHA256 defined by the profile. An absolute container path such as `/outputs/core.tsv` is not a portable result descriptor. TSV files have a header, actual tab delimiters, no extra unnamed dataframe-index column, and empty fields for missing values; do not write textual `NA`, `NaN` or infinity where a profile requires an empty field. Supplemental native diagnostics may be separate files.

### differential_expression/bulk_design_counts@1.0.0

Core TSV columns are `feature_id`, `effect`, `effect_kind`, `statistic`, `pvalue`, `padj`, `test_status`. Keep every input feature exactly once in input feature order, including untested features. `feature_id` is the unchanged string identifier. `effect` is the native log2 fold change for numerator relative to denominator; `effect_kind` is exactly `log2_fold_change`. The statistic retains the native method's meaning, recorded in provenance, and is not numerically comparable across tests. `test_status` is exactly `tested` or `filtered_or_unestimable`. A `tested` row has finite numeric effect, statistic, pvalue and padj; probabilities lie in [0,1]. For an unavailable native statistic, use an empty field and the `filtered_or_unestimable` status, preserving any other available native values. Do not invent a statistic for a failed test. This profile supports an estimable additive categorical design specified by the request, including nuisance covariates and more than two design levels; the contrast selects numerator/denominator. The condition-only limitation of older profiles does not apply here. Adjustment scope and all original-method filtering are recorded.

### cell_annotation/reference_transfer@2.0.0

Core TSV columns are `object_id`, `label`, `assignment_status`, `score`, `score_kind`, with one row per query object in its original order. `assignment_status` is exactly `assigned` or `unassigned`. Assigned labels must be nonempty strings in the reference vocabulary. Unassigned labels must be the empty string, even when the native method spells abstention `unassigned` or uses NA. A score is a finite native number or an empty field. An empty score has `score_kind=not_available`, and this value is used only for an empty score. A present score has a nonempty native meaning (similarity, margin, class probability, etc.). Abstention does not require discarding an available native score. Probability calibration and biological correctness are not inferred from the interface.

### dimensionality_reduction/atac_binary_embedding@1.0.0

Core h5ad X has shape (input cells, requested n_components), finite latent coordinates, with the entire matrix not all zero. Keep input obs_names and obs.sample_id exactly in order. var_names are `dimension_1` through `dimension_K`. Required uns.biopack fields are semantic_type=embedding, modality=atac, scale=embedding, unit=latent_coordinate, source_contract_id=request.contract_id, source_matrix_sha256=request.inputs.matrix.sha256, source_region_set_sha256=request.inputs.matrix.region_set_sha256, and a nonempty method string. The input is measured binary region presence, not fragment counts or precomputed TF-IDF. Preserve the native documented model preprocessing and coordinate meaning; do not relabel a corrected matrix or predicted accessibility as an embedding.

### peak_calling/bulk_paired_alignment@2.0.0

Core TSV columns are `peak_id`, `chrom`, `start`, `end`, `score`, `score_kind`, `pvalue`, `qvalue`, `assembly`. IDs are nonempty and unique; coordinates are unique, integer, zero-based half-open intervals within the declared chromosomes/reference lengths. Order rows lexically by chrom, then numerically by start and end. Assembly equals the input assembly. score_kind is nonempty and states the original score's actual meaning. Available score/pvalue/qvalue values are finite; pvalue/qvalue are probabilities in [0,1], not negative log10 probabilities. Every returned peak has a native qvalue satisfying the requested threshold. No-peak tables retain headers and require real execution and original-method evidence; an empty fabricated table is not success. Already deduplicated paired BAMs must not acquire an implicit second Tn5 shift or an undeclared counting-unit change.

### multimodal_integration/paired_rna_atac_presence@1.0.0

Core h5ad X has shape (all RNA objects, requested components), finite coordinates, with the entire matrix not all zero. obs_names keep RNA input order; obs has rna_id, atac_id and sample_id from the explicit mapping in that order. var_names are dimension_1 through dimension_K. uns.biopack has semantic_type=joint_embedding, source_contract_id=request.contract_id, pairing=request.inputs.pairs.pairing, and rna_sha256/atac_sha256/pairs_sha256 matching the input descriptors. A user-declared pairing must not be upgraded to independently verified biological identity.

### spatial_mapping/reference_populations@1.0.0

Core h5ad rows are lexically sorted unique reference labels; columns are all input spatial object IDs in their original order. obs.n_reference_cells equals reference group sizes. X contains finite probabilities in [0,1], each population row summing to one across locations (absolute tolerance 1e-5). This represents population-to-location allocation, not cell-type composition per location. uns.biopack has semantic_type=population_location_probability, normalization_axis=locations_per_population, source_contract_id=request.contract_id, and reference_sha256/spatial_sha256/training_features_sha256 matching input descriptors. Original method scores and objectives remain distinct from independent biological validation.

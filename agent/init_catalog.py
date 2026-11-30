"""Deterministic authoring source for the initial catalogue; never run during analysis."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, write_json

# task | Chinese | priority | domains | profile | inputs | output | scientific boundary
ROWS = '''read_qc|读段质量评估|P1|scrna,scatac,bulk_rna,bulk_atac|rna_paired_fastq|reads:paired_fastq,samples:sample_metadata|sample_quality|RNA paired reads; barcode read structures explicit; ATAC needs separate profile
read_preprocess|读段清洗|P1|scrna,bulk_rna|rna_paired_fastq|reads:paired_fastq,samples:sample_metadata|trimmed_reads|Retain declared UMI/barcode segments and read pairing; no alignment
sequence_alignment|参考比对|P1|scrna,bulk_rna|rna_spliced|reads:paired_fastq,reference:reference_sequence,annotation:gene_annotation|alignments|Splice-aware RNA alignment; ATAC alignment is a different profile
expression_quantification|RNA 表达定量|P1|bulk_rna|bulk_alignment_counts|alignment:alignment,annotation:gene_annotation,samples:sample_metadata|gene_counts|Integer fragment assignment to genes; excludes estimated counts and TPM
atac_fragment_generation|ATAC 片段生成|P1|scatac|barcoded_alignment|alignment:alignment,cells:cell_metadata|fragments|Declare duplicate filtering, barcode namespace, sorting and Tn5 shift exactly once
peak_set_construction|统一区域集合构建|P0|scatac,bulk_atac|interval_union|peaks:genomic_intervals|regions|Union overlapping intervals on one assembly; preserve contributing peak IDs; not peak calling
region_quantification|区域计数|P0|scatac|scatac_fragment_counts|fragments:atac_fragments,regions:genomic_intervals,cells:cell_metadata|region_counts|One deduplicated fragment overlapping each fixed region counts once; multi-region overlaps allowed
cell_qc|scRNA 质量评估与筛选|P0|scrna|rna_counts|matrix:rna_count_matrix|cell_quality|Observed UMI counts only; total counts and detected genes; no inferred ATAC metrics
doublet_detection|双细胞识别|P0|scrna|rna_counts_per_library|matrix:rna_count_matrix|doublets|Simulate within physical capture library; score is method specific, not automatically probability
ambient_rna_correction|环境 RNA 校正|P1|scrna|empty_droplet_counts|matrix:rna_count_matrix,empty_droplets:rna_count_matrix|corrected_expression|Requires measured empty droplets and shared feature namespace; corrected estimates not raw counts
expression_normalization|RNA 表达归一化|P0|scrna|library_log1p|matrix:rna_count_matrix|expression|Library sum scaling then natural log1p exactly once; zero-library cells rejected
feature_selection|特征选择|P0|scrna|rna_log_hvg|matrix:rna_log_matrix|selected_features|RNA variance-based variable genes; excludes ATAC region frequency selection
dimensionality_reduction|降维|P0|scatac|atac_tfidf_embedding|matrix:atac_tfidf_matrix|embedding|Input already TF-IDF; cell embedding only; no corrected count matrix claim
cell_clustering|细胞聚类|P0|scrna,scatac,rna_atac|embedding_partition|matrix:embedding|clusters|Partition supplied embedding; feature-space and graph methods require separate profiles
batch_integration|同模态批次整合|P0|scrna|rna_embedding|matrix:rna_log_matrix|embedding|Requires batch/sample metadata; embedding only, not corrected expression or multimodal integration
cell_annotation|细胞类型注释|P0|scrna|reference_transfer|query:rna_log_matrix,reference:rna_log_matrix|annotations|Same measured RNA features/species/normalization; reference obs.label required; no pretrained or cross-modal substitution
marker_detection|群体标记特征识别|P0|scrna|rna_group_markers|matrix:rna_log_matrix|markers|Group-vs-rest cell ranking; obs.group required; not biological-replicate condition inference
pseudobulk_aggregation|伪 bulk 聚合|P0|scrna|rna_counts|matrix:rna_count_matrix|pseudobulk_counts|Sum raw counts by sample_id and cell_type; donor and condition retained; no log sums or pseudoreplication
differential_expression|差异表达|P0|bulk_rna|bulk_counts|matrix:bulk_rna_counts|differential_features|Independent biological samples, condition contrast numerator/denominator; raw integer counts; paired designs excluded here
differential_splicing|差异剪接|P1|bulk_rna|junction_usage|junctions:junction_counts,samples:sample_design|splicing_events|Junction cluster usage with biological replicates; not gene-level expression
differential_abundance|细胞组成差异|P1|scrna,scatac|sample_cell_type_counts|matrix:cell_type_counts,samples:sample_design|abundance_effects|Compositional cell-type counts per biological sample; cells not replicates
bulk_deconvolution|bulk RNA 细胞组成估计|P1|bulk_rna|reference_proportions|bulk:bulk_rna_normalized,reference:rna_log_matrix|proportions|Nonnegative proportions sum to one; relative enrichment scores require another profile
atac_qc|ATAC 质量评估与筛选|P0|scatac|fragment_peak_qc|fragments:atac_fragments,regions:genomic_intervals,cells:cell_metadata|atac_quality|FRiP numerator is unique retained fragments overlapping any peak; denominator all retained fragments; no TSS without annotation
peak_calling|可及性峰识别|P0|bulk_atac|bulk_paired_alignment|alignment:alignment,samples:sample_metadata|peaks|Paired-end ATAC BAM, per biological sample peak calling; not consensus peak merging
accessibility_normalization|可及性矩阵变换|P0|scatac|tfidf|matrix:atac_count_matrix|accessibility|TF=count/cell_total; IDF=log(1+n_cells/document_frequency); zero regions get zero weight; not RNA log normalization
differential_accessibility|差异可及性|P0|bulk_atac|bulk_region_counts|matrix:bulk_atac_counts|differential_features|Common fixed region set, raw fragment counts and independent biological replicates; not cell markers
motif_enrichment|motif 富集|P1|scatac,bulk_atac|target_background_regions|targets:genomic_intervals,background:genomic_intervals,reference:reference_sequence,motifs:motif_library|motif_enrichment|Explicit GC/length background policy; same genome assembly and motif version
motif_activity|motif 活性估计|P1|scatac,bulk_atac|bias_corrected_deviation|matrix:atac_count_matrix,matches:motif_matches,background:background_regions|motif_deviations|Bias-corrected deviations; not TF abundance or proven TF binding
gene_activity_estimation|ATAC gene activity 估计|P1|scatac,bulk_atac|region_gene_sum|matrix:atac_count_matrix,annotation:gene_annotation,links:region_gene_map|gene_activity|Accessibility proxy with explicit region-gene weights; never measured RNA
peak_gene_linking|peak–gene 关联|P1|rna_atac|paired_correlation|rna:rna_log_matrix,atac:atac_count_matrix,pairs:paired_modalities,annotation:gene_annotation|peak_gene_links|Paired observed cells; association is not causality; genomic distance declared
multimodal_integration|RNA+ATAC 联合表征|P0|rna_atac|paired_rna_atac|rna:rna_count_matrix,atac:atac_count_matrix,pairs:paired_modalities|joint_embedding|Complete explicit one-to-one observed mapping; user declaration distinguished from independently checked provenance
modality_matching|RNA–ATAC 对象匹配|P1|rna_atac|unpaired_matching|rna:rna_log_matrix,atac:atac_count_matrix|inferred_matches|Predicted match weights are algorithmic hypotheses, never measured pairing
modality_prediction|RNA↔ATAC 预测|P1|rna_atac|atac_to_rna_inference|source:atac_count_matrix,model:model_bundle,targets:gene_features|predicted_rna|Frozen compatible model; predicted expression, not observed RNA; training separate
grn_inference|调控网络推断|P0|scrna,bulk_rna|expression_tf_targets|matrix:rna_log_matrix,tfs:gene_features|network|TF-target association scores and rank; no invented direction sign or causal claim; no ATAC requirement
regulon_activity|调控子活性|P1|scrna,bulk_rna|expression_regulon_scores|matrix:rna_log_matrix,regulons:gene_sets|regulon_scores|Given regulons; not de novo regulatory network inference
cell_communication|细胞通讯推断|P1|scrna|ligand_receptor_groups|matrix:rna_log_matrix,resource:ligand_receptor_database|communication|Group-pair ligand-receptor expression inference; sample and cell-group metadata required; no causal claim
trajectory_inference|轨迹与伪时间|P1|scrna,scatac|rooted_embedding|matrix:embedding,root:object_ids|trajectory|Specified root and embedding; pseudotime is dimensionless, not chronological age
rna_velocity|RNA velocity|P1|scrna|spliced_unspliced|spliced:spliced_counts,unspliced:unspliced_counts|velocity|Measured layers with shared IDs and count provenance; no inference from total RNA alone
functional_enrichment|功能富集|P0|scrna,bulk_rna|overrepresentation|genes:gene_features,background:gene_features,gene_sets:gene_sets|enrichment|ORA target subset of explicit measured universe; hypergeometric upper tail; BH over tested nonempty terms
gene_set_scoring|基因集评分|P1|scrna,bulk_rna|expression_scores|matrix:rna_log_matrix,gene_sets:gene_sets|gene_set_scores|Per-object expression score, no enrichment p-value or significance interpretation'''

def obj(properties, required=None):
    return {"type":"object", "properties":properties,"required":list(properties) if required is None else required,"additionalProperties":False}
S={"type":"string","minLength":1}
N={"type":"number"}
I={"type":"integer","minimum":1}

MATRIX_TYPES = {
 "rna_count_matrix":("rna","raw_counts","cell","molecule"),
 "rna_log_matrix":("rna","log1p_normalized","cell","log_expression"),
 "bulk_rna_counts":("rna","raw_counts","biological_sample","fragment"),
 "rna_pseudobulk_counts":("rna","raw_counts","pseudobulk_sample","molecule"),
 "atac_pseudobulk_counts":("atac","raw_counts","pseudobulk_sample","fragment"),
 "bulk_rna_normalized":("rna","normalized","biological_sample","expression"),
 "atac_count_matrix":("atac","raw_counts","cell","fragment"),
 "bulk_atac_counts":("atac","raw_counts","biological_sample","fragment"),
 "atac_tfidf_matrix":("atac","tfidf","cell","tfidf"),
 "embedding":("derived","embedding","cell","dimensionless"),
 "spliced_counts":("rna","spliced_counts","cell","molecule"),
 "unspliced_counts":("rna","unspliced_counts","cell","molecule"),
 "cell_type_counts":("derived","raw_counts","biological_sample","cell")}

def descriptor(kind):
    p={"path":S,"sha256":{"type":"string","pattern":"^[a-f0-9]{64}$"},"format":{"enum":["h5ad","tsv","bed","fastq","bam","fasta","json","gmt"]},"semantic_type":{"const":kind}}
    required=["path","format","semantic_type","sha256"]
    if kind in MATRIX_TYPES:
        modality,scale,unit,count_unit=MATRIX_TYPES[kind]
        p.update({"format":{"const":"h5ad"},"modality":{"const":modality},"scale":{"const":scale},"observation_unit":{"const":unit},"unit":{"const":count_unit},"axis":{"const":"observations_by_features"},"layer":S,"species":S,"feature_namespace":S,"feature_version":S,"normalization":S})
        required += ["modality","scale","observation_unit","unit","axis","layer","species","feature_namespace","feature_version","normalization"]
        if modality=="atac":
            p.update({"assembly":S,"region_set_version":S,"coordinates":{"const":"0-based-half-open"}})
            required += ["assembly","region_set_version","coordinates"]
    if kind in ("atac_fragments","genomic_intervals"):
        p.update({"assembly":S,"coordinates":{"const":"0-based-half-open"},"chromosome_style":{"enum":["chr","bare"]},"region_set_version":S})
        required += ["assembly","coordinates","chromosome_style"]
    if kind=="genomic_intervals":
        p["format"]={"const":"bed"}; required += ["region_set_version"]
    if kind=="atac_fragments":
        p.update({"format":{"const":"tsv"},"barcode_namespace":S,"sorted":{"const":True},"index":{"type":["string","null"]},"duplicates":{"const":"collapsed"},"tn5_shift":{"enum":["applied","not_applied"]}})
        required += ["barcode_namespace","sorted","index","duplicates","tn5_shift"]
    if kind=="paired_modalities":
        p.update({"format":{"const":"tsv"},"pairing":{"enum":["user_declared","source_verified"]},"source":S})
        required += ["pairing","source"]
    if kind in ("gene_features","gene_sets"):
        p.update({"species":S,"feature_namespace":S,"feature_version":S}); required += ["species","feature_namespace","feature_version"]
    return obj(p,required)

PARAMS={
 "cell_qc/rna_counts":obj({"min_counts":{"type":"integer","minimum":0},"min_genes":{"type":"integer","minimum":0}}),
 "expression_normalization/library_log1p":obj({"target_sum":{"type":"number","exclusiveMinimum":0}}),
 "feature_selection/rna_log_hvg":obj({"n_features":I}),
 "dimensionality_reduction/atac_tfidf_embedding":obj({"n_components":I,"seed":{"type":"integer","minimum":0}}),
 "cell_clustering/embedding_partition":obj({"n_clusters":I,"seed":{"type":"integer","minimum":0}}),
 "cell_annotation/reference_transfer":obj({}),
 "pseudobulk_aggregation/rna_counts":obj({"min_cells":I}),
 "accessibility_normalization/tfidf":obj({}),
 "peak_set_construction/interval_union":obj({}),
 "region_quantification/scatac_fragment_counts":obj({}),
 "atac_qc/fragment_peak_qc":obj({"min_fragments":{"type":"integer","minimum":0},"min_frip":{"type":"number","minimum":0,"maximum":1}}),
 "functional_enrichment/overrepresentation":obj({}),
 "differential_expression/bulk_counts":obj({"contrast":obj({"column":{"const":"condition"},"numerator":S,"denominator":S}),"alpha":{"type":"number","exclusiveMinimum":0,"exclusiveMaximum":1}}),
 "differential_accessibility/bulk_region_counts":obj({"contrast":obj({"column":{"const":"condition"},"numerator":S,"denominator":S}),"alpha":{"type":"number","exclusiveMinimum":0,"exclusiveMaximum":1}}),
 "multimodal_integration/paired_rna_atac":obj({"n_components":I,"seed":{"type":"integer","minimum":0}})
}

OUTPUTS={
 "sample_quality":("tsv",["sample_id","read_id","n_reads","mean_quality","gc_fraction","adapter_fraction","report_path"]),
 "trimmed_reads":("tsv",["sample_id","read1_path","read2_path","retained_pairs","discarded_pairs","barcode_umi_policy"]),
 "alignments":("tsv",["sample_id","alignment_path","index_path","assembly","mapped_reads","total_reads","splice_aware"]),
 "gene_counts":("h5ad",["obs_names","var_names","X","uns/quantification_unit","uns/reference_version"]),
 "fragments":("tsv",["chrom","start","end","barcode","multiplicity"]),
 "doublets":("tsv",["object_id","doublet_score","is_doublet","score_kind","library_id"]),
 "corrected_expression":("h5ad",["obs_names","var_names","X","obs/contamination_fraction","uns/correction"]),
 "markers":("tsv",["group","reference_group","feature_id","rank","score","score_kind","pvalue","padj"]),
 "splicing_events":("tsv",["event_id","event_definition","delta_usage","statistic","pvalue","padj","test_status"]),
 "abundance_effects":("tsv",["cell_group","effect","effect_kind","reference_group","pvalue","padj","test_status"]),
 "proportions":("tsv",["sample_id","cell_type","proportion","fit_diagnostic"]),
 "peaks":("bed",["chrom","start","end","peak_id","score","sample_id"]),
 "motif_enrichment":("tsv",["motif_id","target_hits","background_hits","effect","pvalue","padj","background_policy"]),
 "motif_deviations":("h5ad",["obs_names","var_names","X","uns/score_kind","uns/motif_version"]),
 "gene_activity":("h5ad",["obs_names","var_names","X","uns/semantic_type","uns/region_gene_rule"]),
 "peak_gene_links":("tsv",["region_id","gene_id","distance_bp","score","score_kind","pvalue","padj","evidence_kind"]),
 "inferred_matches":("tsv",["rna_id","atac_id","weight","score_kind","pairing_evidence"]),
 "predicted_rna":("h5ad",["obs_names","var_names","X","uns/target_scale","uns/model_sha256","uns/estimate_type"]),
 "trained_model":("json",["model_path","sha256","source_modality","target_modality","feature_ids","training_split","model_version"]),
 "network":("tsv",["tf_id","target_id","score","score_kind","rank","effect_sign"]),
 "regulon_scores":("h5ad",["obs_names","var_names","X","uns/score_kind","uns/regulon_version"]),
 "communication":("tsv",["sample_id","sender","receiver","ligand","receptor","score","score_kind","pvalue","padj"]),
 "trajectory":("tsv",["object_id","pseudotime","branch","root_id","trajectory_graph_path"]),
 "velocity":("h5ad",["obs_names","var_names","layers/velocity","obsp/transitions","uns/model","uns/source_layers"]),
 "gene_set_scores":("h5ad",["obs_names","var_names","X","uns/score_kind","uns/gene_set_version"]),
 "cell_quality":("tsv",["object_id","total_counts","n_genes","keep"]),
 "expression":("h5ad",["obs_names","var_names","X"]),
 "accessibility":("h5ad",["obs_names","var_names","X"]),
 "embedding":("h5ad",["obs_names","X"]),
 "clusters":("tsv",["object_id","cluster"]),
 "annotations":("tsv",["object_id","label","assignment_status","score","score_kind"]),
 "selected_features":("tsv",["feature_id","score","rank","selected"]),
 "region_counts":("h5ad",["obs_names","var_names","layers/counts"]),
 "regions":("bed",["chrom","start","end","region_id","source_ids"]),
 "atac_quality":("tsv",["object_id","n_fragments","frip","keep"]),
 "pseudobulk_counts":("h5ad",["obs_names","var_names","layers/counts","obs/n_cells","obs/sample_id","obs/donor_id","obs/condition","obs/cell_type","uns/source_mapping"]),
 "differential_features":("tsv",["feature_id","effect","effect_kind","statistic","pvalue","padj","test_status"]),
 "enrichment":("tsv",["term","overlap","set_size","pvalue","padj","genes"]),
 "joint_embedding":("h5ad",["obs_names","X","obs/rna_id","obs/atac_id"])
}
EXTRAS=[
 ("dimensionality_reduction","rna_log_embedding","scrna","matrix:rna_log_matrix","embedding","Measured RNA log expression; no implicit scaling"),
 ("feature_selection","atac_frequency","scatac","matrix:atac_count_matrix","selected_features","Region detection frequency; not RNA HVG"),
 ("multimodal_integration","unpaired_rna_atac","rna_atac","rna:rna_count_matrix,atac:atac_count_matrix","joint_embedding","No observed pairing; retain modality and source identity"),
 ("multimodal_integration","partially_paired_rna_atac","rna_atac","rna:rna_count_matrix,atac:atac_count_matrix,pairs:paired_modalities","joint_embedding","Explicit observed subset plus unmatched IDs; do not complete missing pairs by row position"),
 ("functional_enrichment","ranked_list","scrna,bulk_rna","ranking:ranked_genes,gene_sets:gene_sets","enrichment","Complete signed ranked universe required; significant subset is not a ranked universe"),
 ("cell_annotation","pretrained_rna","scrna","query:rna_log_matrix,model:model_bundle","annotations","Frozen model with compatible feature namespace, species and normalization; asset required by contract"),
 ("cell_annotation","rna_to_atac_transfer","rna_atac","query:atac_count_matrix,reference:rna_log_matrix,annotation:gene_annotation","annotations","ATAC query and RNA reference require declared bridge; gene activity not observed RNA"),
 ("grn_inference","rna_atac_motif","rna_atac","rna:rna_log_matrix,atac:atac_count_matrix,motifs:motif_matches,tfs:gene_features,pairs:paired_modalities","network","Requires explicit RNA ATAC mapping and versioned motif prior"),
 ("differential_expression","rna_pseudobulk","scrna","matrix:rna_pseudobulk_counts","differential_features","Raw aggregation with per-group n_cells and source map; donor is statistical unit"),
 ("differential_accessibility","atac_pseudobulk","scatac","matrix:atac_pseudobulk_counts","differential_features","Raw fragment aggregation with n_cells and source map; common regions"),
 ("region_quantification","bulk_fragment_counts","bulk_atac","fragments:atac_fragments,regions:genomic_intervals,cells:sample_metadata","region_counts","Barcode field represents sample identity; fragment counts on fixed regions"),
 ("region_quantification","scatac_insertions","scatac","fragments:atac_fragments,regions:genomic_intervals,cells:cell_metadata","region_counts","Two Tn5 insertion endpoints; apply shift only if not already applied"),
 ("region_quantification","scatac_binary","scatac","fragments:atac_fragments,regions:genomic_intervals,cells:cell_metadata","region_counts","Presence absence per cell region; no depth count interpretation"),
 ("expression_quantification","bulk_estimated_counts","bulk_rna","reads:paired_fastq,reference:reference_sequence","gene_counts","Fractional transcript estimated counts; not integer observed gene counts"),
 ("expression_quantification","scrna_umi_counts","scrna","reads:paired_fastq,reference:reference_sequence,cells:cell_metadata","gene_counts","Explicit barcode UMI layout, whitelist, deduplication; not bulk quantification"),
 ("sequence_alignment","atac_paired","scatac,bulk_atac","reads:paired_fastq,reference:reference_sequence","alignments","Unspliced paired-end genomic alignment; preserve barcode tags"),
 ("batch_integration","rna_corrected_matrix","scrna","matrix:rna_log_matrix","expression","Corrected expression output; not embedding interchangeability"),
 ("modality_prediction","atac_to_rna_training","rna_atac","rna:rna_count_matrix,atac:atac_count_matrix,pairs:paired_modalities","trained_model","Fit on declared training split; model training separate from inference")]

def main():
    rows=[r.split("|") for r in ROWS.splitlines()]
    originals={r[0]:r for r in rows}
    for task,profile,domains,inputs,output,boundary in EXTRAS:
        base=originals[task]
        rows.append([task,base[1],base[2],domains,profile,inputs,output,boundary])
    protocol=obj({"protocol_version":{"const":"1.0.0"},"contract_id":S,"inputs":{"type":"object"},"parameters":{"type":"object"},"execution":obj({"seed":{"type":"integer","minimum":0},"timeout_seconds":I,"cpus":I,"memory_mb":I,"network":{"const":False}})})
    write_json(ROOT/"task_specs/protocol.schema.json",protocol)
    types=sorted({field.split(":")[1] for r in rows for field in r[5].split(",")})
    for kind in types:
        write_json(ROOT/f"data_types/{kind}.schema.json",descriptor(kind))
    summary=[]
    for task,zh,priority,domains,profile,inputs,output,boundary in rows:
        key=f"{task}/{profile}"; folder=ROOT/"task_specs"/key
        fields=dict(x.split(":") for x in inputs.split(","))
        props={name:{"$ref":f"../../../data_types/{kind}.schema.json"} for name,kind in fields.items()}
        write_json(folder/"input.schema.json",obj(props))
        # Unknown scientific options are not accepted as arbitrary dictionaries.
        write_json(folder/"parameters.schema.json",PARAMS.get(key,obj({})))
        fmt,columns=OUTPUTS.get(output,("tsv",["object_id",output]))
        write_json(folder/"output.schema.json",obj({"path":S,"format":{"const":fmt},"semantic_type":{"const":output},"sha256":{"type":"string","pattern":"^[a-f0-9]{64}$"}}))
        executable=key in PARAMS
        gaps=[] if executable else ["Task-specific content validator not implemented","Scientific parameter schema requires review","Positive and negative executable fixtures not yet implemented","Core output field semantics require review"]
        spec={"task_id":task,"profile_id":profile,"schema_version":"1.0.0","contract_id":key+"@1.0.0","name":{"en":task.replace('_',' '),"zh":zh},"aliases":[],"domains":domains.split(','),"priority":priority,"lifecycle":"draft","goal":zh,"scope":boundary,"excludes":boundary,"input_schema":str((folder/"input.schema.json").relative_to(ROOT)).replace('\\','/'),"parameter_schema":str((folder/"parameters.schema.json").relative_to(ROOT)).replace('\\','/'),"output_schema":str((folder/"output.schema.json").relative_to(ROOT)).replace('\\','/'),"protocol":"task_specs/protocol.schema.json","inputs":[{"role":name,"type":kind,"cardinality":1,"required":True,"identity":"Explicit unique obs/feature IDs or typed table IDs; preserve declared order"} for name,kind in fields.items()],"outputs":{"core":{"semantic_type":output,"format":fmt,"fields":columns,"order":"Input object/feature order unless ranked; rank ascending with stable ID tie break","missing":"No silently dropped objects; unavailable statistics nullable only with test_status","units":"See profile scope and docs/output-semantics.md"}},"semantic_constraints":[boundary,"No implicit modality, scale, assembly or identity conversion","IDs, provenance and reference versions must agree across inputs"],"assets":{"required_roles":[n for n in fields if n in ("model","reference","motifs","resource","annotation")],"policy":"Version and SHA256 required; algorithm-specific assets must be resolved by descriptor, never undocumented required extras"},"allowed_conversions":["Sparse-preserving physical conversion with ID and numerical equality checks"],"forbidden_conversions":["Inferring counts from filename/X","Implicit log1p","Treating cells as biological replicates","Treating predicted matches as measured pairing"],"validators":{"input":"biopack.validation:validate_inputs" if executable else None,"output":"biopack.validation:validate_output" if executable else None},"examples":[],"definition_gaps":gaps,"validation_gaps":["Profile has not completed full validated lifecycle review and evidence requirements"],"basis":["User requirements 2026-11-23 sections 2-4", "https://www.openproblems.bio/documentation/create_task/design-api/"],"edam":{"id":None,"reason":"No exact term independently verified"},"history":[{"version":"1.0.0","change":"Initial draft; no compatibility promise until frozen"}],"compatibility":"Exact contract_id and content prerequisites only"}
        write_json(folder/"spec.json",spec); summary.append({k:spec[k] for k in ("contract_id","task_id","domains","priority","lifecycle")})
    write_json(ROOT/"taxonomy/index.json",{"version":"0.1.0","domains":["scrna","scatac","rna_atac","bulk_rna","bulk_atac"],"profiles":summary})
    (ROOT/"docs").mkdir(exist_ok=True)
    (ROOT/"docs/catalog.md").write_text("# Generated catalogue\n\n"+"\n".join(f"- `{s['contract_id']}` — {s['priority']}, {s['lifecycle']}" for s in summary)+"\n",encoding="utf-8")

if __name__=="__main__": main()

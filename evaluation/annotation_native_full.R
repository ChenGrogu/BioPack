# Original package calls, independent of adapter implementation and helpers.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==4L)
load_expression <- function(role) {
    x <- as(Matrix::readMM(file.path(args[1],paste0(role,'.mtx'))),'CsparseMatrix')
    dimnames(x) <- list(read.delim(file.path(args[1],'features.tsv'))$gene,
                       read.delim(file.path(args[1],paste0(role,'.ids')))$id)
    x
}
ref <- load_expression('reference'); test <- load_expression('query')
labels <- read.delim(file.path(args[1],'labels.tsv'),stringsAsFactors=FALSE)$label
stopifnot(identical(rownames(ref),rownames(test)),length(labels)==ncol(ref))
set.seed(as.integer(args[3]))
emit <- function(x,name) write.table(x,file.path(args[2],name),sep='\t',quote=TRUE,row.names=FALSE,na='')
if(args[4]=='singler') {
    stopifnot(as.character(packageVersion('SingleR'))=='2.8.0',as.character(packageVersion('scran'))=='1.34.0')
    answer <- SingleR::SingleR(test=test,ref=ref,labels=labels,de.method='wilcox',de.n=10L,
        quantile=0.8,fine.tune=TRUE,tune.thresh=0.05,prune=TRUE,aggr.ref=FALSE,
        check.missing=TRUE,BPPARAM=BiocParallel::SerialParam())
    stopifnot(identical(rownames(answer),colnames(test)))
    score <- as.numeric(answer$delta.next)
    emit(data.frame(object_id=colnames(test),label=answer$labels,assignment_status='assigned',
        score=ifelse(is.finite(score),score,NA_real_),score_kind=ifelse(is.finite(score),'singler_delta_next','not_available')),'original.tsv')
    emit(data.frame(object_id=colnames(test),pruned_label=answer$pruned.labels,pruned=is.na(answer$pruned.labels)),'pruning.tsv')
    emit(cbind(data.frame(object_id=colnames(test)),as.data.frame(answer$scores)),'scores.tsv')
} else {
    stopifnot(as.character(packageVersion('scmap'))=='1.28.0')
    r <- SingleCellExperiment::SingleCellExperiment(assays=list(logcounts=ref))
    q <- SingleCellExperiment::SingleCellExperiment(assays=list(logcounts=test))
    SummarizedExperiment::rowData(r)$feature_symbol <- rownames(ref)
    SummarizedExperiment::rowData(q)$feature_symbol <- rownames(test)
    SummarizedExperiment::colData(r)$cell_type <- labels
    r <- scmap::selectFeatures(r,n_features=500L,suppress_plot=TRUE)
    r <- scmap::indexCluster(r,cluster_col='cell_type')
    answer <- scmap::scmapCluster(q,index_list=list(reference=S4Vectors::metadata(r)$scmap_cluster_index),threshold=0.7)
    assigned <- answer$combined_labs!='unassigned'
    score <- as.numeric(answer$scmap_cluster_siml[,1])
    emit(data.frame(object_id=colnames(test),label=ifelse(assigned,answer$combined_labs,''),
        assignment_status=ifelse(assigned,'assigned','unassigned'),score=ifelse(is.finite(score),score,NA_real_),
        score_kind=ifelse(is.finite(score),'scmap_cluster_consensus_similarity','not_available')),'original.tsv')
    emit(data.frame(feature_id=rownames(r),selected=SummarizedExperiment::rowData(r)$scmap_features,
        score=SummarizedExperiment::rowData(r)$scmap_scores),'reference_features.tsv')
}
saveRDS(answer,file.path(args[2],'original.rds'))
writeLines(capture.output(sessionInfo()),file.path(args[2],'R-session.txt'))

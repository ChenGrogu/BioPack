args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==3L, as.character(packageVersion('scmap'))=='1.28.0')
suppressPackageStartupMessages(library(scmap))
suppressPackageStartupMessages(library(SingleCellExperiment))
suppressPackageStartupMessages(library(Matrix))
input <- args[1]; output <- args[2]
read_ids <- function(name) read.delim(file.path(input,name),stringsAsFactors=FALSE,check.names=FALSE,na.strings=character())
features <- read_ids('features.tsv')$feature_id
query_ids <- read_ids('query.tsv')$object_id
ref_ids <- read_ids('reference.tsv')
q <- as(readMM(file.path(input,'query.mtx')),'CsparseMatrix')
r <- as(readMM(file.path(input,'reference.mtx')),'CsparseMatrix')
stopifnot(nrow(q)==length(features), nrow(r)==length(features), ncol(q)==length(query_ids), ncol(r)==nrow(ref_ids))
dimnames(q) <- list(features,query_ids);dimnames(r) <- list(features,ref_ids$object_id)
reference <- SingleCellExperiment(assays=list(logcounts=r))
query <- SingleCellExperiment(assays=list(logcounts=q))
rowData(reference)$feature_symbol <- features;rowData(query)$feature_symbol <- features
colData(reference)$label <- ref_ids$label
set.seed(as.integer(args[3]))
reference <- selectFeatures(reference,n_features=500L,suppress_plot=TRUE)
reference <- indexCluster(reference,cluster_col='label')
native <- scmapCluster(query,index_list=list(reference=metadata(reference)$scmap_cluster_index),threshold=0.7)
stopifnot(length(native$combined_labs)==length(query_ids),nrow(native$scmap_cluster_siml)==length(query_ids))
assigned <- native$combined_labs!='unassigned'
scores <- as.numeric(native$scmap_cluster_siml[,1])
core <- data.frame(object_id=query_ids,label=ifelse(assigned,native$combined_labs,''),assignment_status=ifelse(assigned,'assigned','unassigned'),score=scores,score_kind=ifelse(is.finite(scores),'scmap_cluster_consensus_similarity','not_available'))
core$score[!is.finite(core$score)] <- NA_real_
write.table(core,file.path(output,'annotations.tsv'),sep='\t',quote=TRUE,row.names=FALSE,na='')
write.table(data.frame(feature_id=features,selected=rowData(reference)$scmap_features,score=rowData(reference)$scmap_scores),file.path(output,'reference_features.tsv'),sep='\t',quote=TRUE,row.names=FALSE,na='')
saveRDS(native,file.path(output,'scmap-native-output.rds'))
saveRDS(metadata(reference)$scmap_cluster_index,file.path(output,'reference-index.rds'))
writeLines(capture.output(sessionInfo()),file.path(output,'logs','R-session.txt'))

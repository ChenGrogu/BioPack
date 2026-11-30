args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==3L)
input <- args[[1]]
output <- args[[2]]
stopifnot(as.character(packageVersion('SingleR')) == '2.8.0')
stopifnot(as.character(packageVersion('scran')) == '1.34.0')
suppressPackageStartupMessages(library(SingleR))
suppressPackageStartupMessages(library(Matrix))
read_ids <- function(name) read.delim(file.path(input, name), stringsAsFactors=FALSE,
                                    check.names=FALSE, na.strings=character(), quote='"')
features <- read_ids('features.tsv')$feature_id
query_ids <- read_ids('query.tsv')$object_id
ref_ids <- read_ids('reference.tsv')
query <- as(readMM(file.path(input, 'query.mtx')), 'CsparseMatrix')
reference <- as(readMM(file.path(input, 'reference.mtx')), 'CsparseMatrix')
stopifnot(nrow(query)==length(features), nrow(reference)==length(features),
          ncol(query)==length(query_ids), ncol(reference)==nrow(ref_ids))
dimnames(query) <- list(features, query_ids)
dimnames(reference) <- list(features, ref_ids$object_id)
set.seed(as.integer(args[[3]]))
prediction <- SingleR(test=query, ref=reference, labels=ref_ids$label,
                      de.method='wilcox', de.n=10L, quantile=0.8,
                      fine.tune=TRUE, tune.thresh=0.05, prune=TRUE,
                      aggr.ref=FALSE, check.missing=TRUE,
                      BPPARAM=BiocParallel::SerialParam())
stopifnot(identical(rownames(prediction), query_ids), !anyNA(prediction$labels))
margin <- as.numeric(prediction$delta.next)
core <- data.frame(object_id=query_ids, label=prediction$labels,
                   assignment_status='assigned', score=margin,
                   score_kind=ifelse(is.finite(margin), 'singler_delta_next', 'not_available'))
core$score[!is.finite(core$score)] <- NA_real_
write.table(core, file.path(output, 'annotations.tsv'), sep='\t', row.names=FALSE,
            quote=TRUE, na='')
diagnostics <- data.frame(object_id=query_ids, pruned_label=prediction$pruned.labels,
                          pruned=is.na(prediction$pruned.labels), stringsAsFactors=FALSE)
write.table(diagnostics, file.path(output, 'pruning.tsv'), sep='\t', row.names=FALSE, quote=TRUE, na='')
write.table(cbind(data.frame(object_id=query_ids), as.data.frame(prediction$scores)),
            file.path(output, 'scores.tsv'), sep='\t', row.names=FALSE, quote=TRUE, na='')
saveRDS(prediction, file.path(output, 'singler-original-output.rds'))
writeLines(capture.output(sessionInfo()), file.path(output, 'logs', 'R-session.txt'))

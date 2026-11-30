# Independent direct-package call. Does not source the adapter or its R helper.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==3L, as.character(packageVersion('SingleR'))=='2.8.0',
          as.character(packageVersion('scran'))=='1.34.0')
read_expression <- function(name) {
    tab <- read.delim(file.path(args[[1]], name), check.names=FALSE, row.names=1L)
    as.matrix(tab)
}
test <- read_expression('test.tsv')
ref <- read_expression('ref.tsv')
labels <- read.delim(file.path(args[[1]], 'labels.tsv'), check.names=FALSE,
                    stringsAsFactors=FALSE, na.strings=character())
stopifnot(identical(rownames(ref), rownames(test)), identical(colnames(ref), labels$object_id))
set.seed(as.integer(args[[3]]))
answer <- SingleR::SingleR(test=test, ref=ref, labels=labels$label, de.method='wilcox',
                           de.n=10L, quantile=0.8, fine.tune=TRUE, tune.thresh=0.05,
                           prune=TRUE, aggr.ref=FALSE, check.missing=TRUE,
                           BPPARAM=BiocParallel::SerialParam())
stopifnot(identical(rownames(answer), colnames(test)))
score <- as.numeric(answer$delta.next)
table <- data.frame(object_id=colnames(test), label=answer$labels, assignment_status='assigned',
                    score=ifelse(is.finite(score),score,NA_real_),
                    score_kind=ifelse(is.finite(score),'singler_delta_next','not_available'))
write.table(table, file.path(args[[2]], 'original.tsv'), sep='\t', quote=TRUE, row.names=FALSE, na='')
write.table(data.frame(object_id=colnames(test), pruned_label=answer$pruned.labels,
                       pruned=is.na(answer$pruned.labels)), file.path(args[[2]], 'pruning.tsv'),
            sep='\t', quote=TRUE, row.names=FALSE, na='')
write.table(cbind(data.frame(object_id=colnames(test)),as.data.frame(answer$scores)),
            file.path(args[[2]], 'scores.tsv'), sep='\t', quote=TRUE, row.names=FALSE, na='')
saveRDS(answer, file.path(args[[2]],'original.rds'))
writeLines(capture.output(sessionInfo()),file.path(args[[2]],'R-session.txt'))

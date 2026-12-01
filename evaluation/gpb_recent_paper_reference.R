args <- commandArgs(trailingOnly=TRUE)
out <- args[[1]]
suppressPackageStartupMessages(library(edgeR))
suppressPackageStartupMessages(library(Matrix))
stopifnot(packageVersion('edgeR') == package_version('4.0.2'))
p <- jsonlite::fromJSON(file.path(out, 'parameters.json'))
counts <- as.matrix(readMM(file.path(out, 'counts.mtx')))
samples <- read.delim(file.path(out, 'samples.tsv'), check.names=FALSE, stringsAsFactors=FALSE)
genes <- readLines(file.path(out, 'genes.txt'))
stopifnot(nrow(counts)==length(genes), ncol(counts)==nrow(samples), !anyDuplicated(genes))
rownames(counts) <- genes
colnames(counts) <- samples$object_id
stopifnot(all(is.finite(counts)), all(counts >= 0), all(counts == floor(counts)))
all_y <- DGEList(counts=counts)
# Literal, prospectively declared interpretation of the published filter.
# It is deliberately not replaced by the usual "expressed in >=6" rule.
stopifnot(p$filter_scope == 'all_input_samples', p$filter_rule == 'exclude_if_low_in_at_least')
keep <- rowSums(cpm(all_y, log=FALSE) < p$cpm_threshold) < p$low_sample_count
selected <- samples[[p$condition_column]] %in% c(p$reference, p$target)
meta <- samples[selected,,drop=FALSE]
line <- factor(meta[[p$block_column]])
condition <- factor(meta[[p$condition_column]], levels=c(p$reference, p$target))
stopifnot(nlevels(line)>=2, all(table(line,condition)>=2))
design <- model.matrix(~line+condition)
stopifnot(qr(design)$rank==ncol(design), nrow(design)>ncol(design), sum(keep)>1)
y <- all_y[keep,selected,keep.lib.sizes=FALSE]
y <- calcNormFactors(y, method='TMM')
y <- estimateDisp(y, design)
fit <- glmFit(y, design)
lrt <- glmLRT(fit, coef=ncol(design))
stats <- topTags(lrt, n=nrow(y), sort.by='none', adjust.method='BH')$table
stopifnot(identical(rownames(stats), genes[keep]))
result <- data.frame(feature_id=genes, tested=keep, logFC=NA_real_, logCPM=NA_real_, LR=NA_real_, PValue=NA_real_, FDR=NA_real_, check.names=FALSE)
result[keep,c('logFC','logCPM','LR','PValue','FDR')] <- stats[,c('logFC','logCPM','LR','PValue','FDR')]
write.table(result, file.path(out,'native_differential.tsv'), sep='\t', quote=FALSE, row.names=FALSE, na='')
write.table(data.frame(sample_id=colnames(y), library_size=y$samples$lib.size, normalization_factor=y$samples$norm.factors), file.path(out,'native_normalization.tsv'), sep='\t', quote=FALSE, row.names=FALSE)
saveRDS(list(y=y,fit=fit,lrt=lrt,design=design),file.path(out,'native_fit.rds'))
writeLines(capture.output(sessionInfo()),file.path(out,'sessionInfo.txt'))
jsonlite::write_json(list(status='completed_original_call', samples=ncol(y), genes_input=length(genes), genes_tested=sum(keep), blocks=nlevels(line), design='~ cell_line + treatment', contrast=paste(p$target,'minus',p$reference), filter_scope=p$filter_scope, filter_interpretation='Literal exclusion when low CPM occurs in at least six of all 31 deposited samples', missing_author_settings='TMM and fixed-line design explicitly reconstructed, not recovered author code', inference='Conditional observed-cell-line treatment association; no population donor claim'),file.path(out,'native_receipt.json'),auto_unbox=TRUE,pretty=TRUE)

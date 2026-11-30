# Data conversion only. Decode the pinned original serialized assay without
# evaluating downloaded scripts or using the separate Salmon estimated counts.
args <- commandArgs(trailingOnly=TRUE)
load(args[1])
stopifnot(exists('airway'))
assays <- attr(attr(airway,'assays'),'data')
counts <- attr(assays,'listData')[[1]]
subjects <- attr(attr(airway,'colData'),'listData')
metadata <- as.data.frame(subjects)
rownames(metadata) <- attr(attr(airway,'colData'),'rownames')
features <- attr(attr(attr(airway,'rowRanges'),'partitioning'),'NAMES')
stopifnot(is.matrix(counts), length(features)==nrow(counts), nrow(metadata)==ncol(counts))
stopifnot(!anyDuplicated(features), !anyDuplicated(rownames(metadata)), all(counts>=0), all(counts==floor(counts)))
rownames(counts) <- features
colnames(counts) <- rownames(metadata)
write.table(counts,args[2],sep='\t',quote=FALSE,col.names=NA)
write.table(metadata,args[3],sep='\t',quote=FALSE,col.names=NA)
writeLines(paste('Exported original raw assay',nrow(counts),ncol(counts)))

# Decode public data in a container. No downloaded source scripts are evaluated.
suppressPackageStartupMessages(library(Matrix))
suppressPackageStartupMessages(library(S4Vectors))
args <- commandArgs(trailingOnly=TRUE)
source <- args[1]; output <- args[2]
for (study in c('segerstolpe')) {
  stem <- paste0('scRNAseq__',study,'-pancreas__2.0.0__')
  suffix <- if (study=='baron') 'counts-human.rds' else 'counts.rds'
  x <- readRDS(file.path(source,paste0(stem,suffix)))
  meta <- readRDS(file.path(source,paste0(stem,if(study=='baron') 'coldata-human.rds' else 'coldata.rds')))
  original_columns <- colnames(meta)
  meta <- as.data.frame(meta)
  names(meta) <- original_columns
  stopifnot(identical(colnames(x), as.character(meta[['Source Name']])))
  rownames(meta) <- meta[['Source Name']]
  features <- as.data.frame(readRDS(file.path(source,paste0(stem,'rowdata.rds'))))
  stopifnot(nrow(features)==nrow(x),'symbol' %in% names(features))
  rownames(x) <- features$symbol
  stopifnot(ncol(x)==nrow(meta), !anyDuplicated(colnames(x)), identical(colnames(x),rownames(meta)))
  stopifnot(all(is.finite(x)),all(x>=0))
  dest <- file.path(output,study);dir.create(dest,recursive=TRUE,showWarnings=FALSE)
  writeMM(as(x,'CsparseMatrix'),file.path(dest,'counts.mtx'))
  write.table(data.frame(feature_id=rownames(x)),file.path(dest,'features.tsv'),sep='\t',quote=TRUE,row.names=FALSE)
  write.table(meta,file.path(dest,'cells.tsv'),sep='\t',quote=TRUE,col.names=NA)
  if(study=='segerstolpe') {
    features <- as.data.frame(readRDS(file.path(source,paste0(stem,'rowdata.rds'))))
    stopifnot(nrow(features)==nrow(x))
    write.table(features,file.path(dest,'rowdata.tsv'),sep='\t',quote=TRUE,col.names=NA)
  }
  cat(study,'genes',nrow(x),'cells',ncol(x),'integer',all(x==floor(x)),'\n')
  print(names(meta)); print(head(meta,2));print(head(rownames(x),5))
}

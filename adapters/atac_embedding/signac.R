args <- commandArgs(trailingOnly=TRUE)
stopifnot(as.character(packageVersion('Signac')) == '1.14.0')
set.seed(as.integer(args[3]))
library(Signac)
library(Matrix)
directory <- args[1]
x <- as(readMM(file.path(directory,'counts.mtx')), 'CsparseMatrix')
colnames(x) <- readLines(file.path(directory,'cells.txt'))
rownames(x) <- readLines(file.path(directory,'regions.txt'))
transformed <- RunTFIDF(x, method=1, scale.factor=10000, verbose=FALSE)
reduced <- RunSVD(transformed, n=as.integer(args[2]), scale.embeddings=TRUE,
                  tol=1e-5, assay='ATAC', verbose=FALSE)
embedding <- SeuratObject::Embeddings(reduced)
options(digits=17)
write.table(data.frame(object_id=rownames(embedding),embedding,check.names=FALSE),
            file.path(directory,'embedding.tsv'),sep='\t',quote=FALSE,row.names=FALSE)
print(sessionInfo())

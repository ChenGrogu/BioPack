# Independent verification calls to edgeR. Does not source the tested adapter.
args <- commandArgs(trailingOnly=TRUE)
suppressPackageStartupMessages(library(edgeR))
counts <- as.matrix(read.delim(args[1],row.names=1,check.names=FALSE))
design_data <- read.delim(args[2],row.names=1,check.names=FALSE)
condition <- factor(design_data$condition,levels=c('untreated','treated'))
design <- model.matrix(~condition)
object <- DGEList(counts=counts)
object <- calcNormFactors(object,method='TMM')
object <- estimateDisp(object,design=design)
model <- glmQLFit(object,design=design,robust=FALSE)
tested <- glmQLFTest(model,coef=2)
out <- topTags(tested,n=nrow(counts),sort.by='none')$table
write.table(out,file=args[3],sep='\t',quote=FALSE,col.names=NA)

args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==2L,as.character(packageVersion('edgeR'))=='4.4.2')
suppressPackageStartupMessages(library(edgeR))
counts <- as.matrix(read.delim(file.path(args[1],'counts.tsv'),row.names=1,check.names=FALSE))
design <- as.matrix(read.delim(file.path(args[1],'design.tsv'),row.names=1,check.names=FALSE))
contrast <- read.delim(file.path(args[1],'contrast.tsv'))$value
stopifnot(identical(colnames(counts),rownames(design)),ncol(design)==length(contrast))
y <- calcNormFactors(DGEList(counts=counts),method='TMM')
y <- estimateDisp(y,design)
fit <- glmQLFit(y,design,robust=FALSE)
test <- glmQLFTest(fit,contrast=contrast)
tab <- topTags(test,n=Inf,sort.by='none')$table
out <- data.frame(feature_id=rownames(tab),effect=tab$logFC,effect_kind='log2_fold_change',
    statistic=tab$F,pvalue=tab$PValue,padj=tab$FDR,test_status='tested')
write.table(out,file.path(args[2],'native.tsv'),sep='\t',row.names=FALSE,quote=FALSE,na='')
saveRDS(test,file.path(args[2],'edgeR-native.rds'))
writeLines(capture.output(sessionInfo()),file.path(args[2],'logs/R-session.txt'))

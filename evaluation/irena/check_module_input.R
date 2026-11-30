# Compare the two documented representations using the same original function.
suppressPackageStartupMessages({library(Seurat);library(Matrix);library(stringr);library(jsonlite)})
for (file in list.files('/upstream/R',pattern='\\.R$',full.names=TRUE)) source(file)
edges <- read.delim('/previous/refined_edges.tsv',check.names=FALSE)
modules <- read.delim('/previous/modules.tsv',row.names=1,check.names=FALSE)
labels <- modules[,'KmeansGroup',drop=FALSE]
net <- network_analysis(edges,labels,TFFDR1=2,TFFDR2=2,ModuleFDR=0.05)
out <- net$TF_module_regulation
stopifnot(all(out$TFGroup %in% unique(labels$KmeansGroup)))
score <- as.numeric(out$LogFDR)
stopifnot(!anyNA(score),all(score>=0))
expected <- net$Cor_EnTFs[out$TF,'TFMinNlogfdr']
stopifnot(isTRUE(all.equal(score,as.numeric(expected),tolerance=1e-12)))
write.table(out,'/outputs/TF_module_regulation.tsv',sep='\t',row.names=FALSE,quote=FALSE)
saveRDS(net,'/outputs/module_network.rds')
write_json(list(status='passed',scope='Module-only direct reference; original function with explicitly projected KmeansGroup assignment input, as upstream quick-start2 fixture; score checked against original retained TF-level statistics',rows=nrow(out),score_scope='TF-wide maximum negative log10 adjusted p, not module-specific p-value'),'/outputs/check.json',pretty=TRUE,auto_unbox=TRUE)

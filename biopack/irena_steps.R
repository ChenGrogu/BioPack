args <- commandArgs(trailingOnly=TRUE);out <- args[[1]]
options(Seurat.object.assay.version='v3')
suppressPackageStartupMessages({library(Seurat);library(Matrix);library(monocle);library(DDRTree);library(pbapply);library(ROCR);library(GenomicRanges);library(TFBSTools);library(Rsamtools);library(reshape2);library(dplyr);library(jsonlite)})
for (file in list.files('/opt/irena/source/R',pattern='\\.R$',full.names=TRUE)) source(file)
p <- fromJSON(file.path(out,'native-parameters.json'));set.seed(p$seed)
readtab <- function(name,...) read.delim(file.path(out,name),check.names=FALSE,...)
writeout <- function(x,name,rownames=FALSE) write.table(x,file.path(out,name),sep='\t',quote=FALSE,row.names=rownames)
if (file.exists(file.path(out,'matrix.mtx'))) {
  genes <- readtab('genes.tsv');objects <- readtab('objects.tsv')$object_id
  x <- as(readMM(file.path(out,'matrix.mtx')),'CsparseMatrix');dimnames(x) <- list(genes$feature_id,objects)
}
if (p$stage=='trajectory_inference') {
  obj <- CreateSeuratObject(counts=x,min.cells=0,min.features=0)
  cds <- get_pseudotime(obj,gene.use=rownames(obj),reverse=FALSE)
  obj <- add_pseudotime(obj,cds)
  writeout(obj@meta.data[,'Pseudotime',drop=FALSE],'native-pseudotime.tsv',TRUE)
} else if (p$stage=='gene_module_detection') {
  obj <- CreateSeuratObject(counts=x,min.cells=0,min.features=0)
  obj <- SetAssayData(obj,layer='data',new.data=x)
  obj$Pseudotime <- readtab('pseudotime.tsv')$Pseudotime
  modules <- irena_step1(obj,metacell_num=p$n_bins,module_number=p$n_modules)
  writeout(modules,'native-modules.tsv',TRUE)
} else if (p$stage=='grn_inference') {
  weights <- GENIE3::GENIE3(as.matrix(x),nCores=1,nTrees=1000)
  writeout(GENIE3::getLinkList(weights),'native-edges.tsv')
} else if (p$stage=='grn_refinement') {
  edges <- readtab('network.tsv');regions <- readtab('regions.tsv')
  if (!all(regions$chrom=='chr20')) stop('E_ASSET: development reference covers hg38 chr20 only')
  load('/opt/irena/source/data/Tranfac201803_Hs_MotifTFsF.rda')
  load('/opt/irena/source/data/Transfac_PWMatrixList.rda')
  gr <- GRanges(regions$chrom,IRanges(regions$start+1,regions$end))
  binding <- identify_region_tfs(gr,regions$feature_id,Tranfac201803_Hs_MotifTFsF,pvalue.cutoff=p$motif_p_value,BSdb=FaFile('/opt/irena/assets/chr20.fa'))
  # Original filtering needs TF/Target names; additional public columns stay intact.
  colnames(edges)[match(c('tf_id','target_id'),colnames(edges))] <- c('TF','Target')
  filtered <- filter_regulation_fimo(binding,edges)
  colnames(filtered)[match(c('TF','Target'),colnames(filtered))] <- c('tf_id','target_id')
  writeout(filtered,'native-edges.tsv');writeout(binding,'motif-bindings.tsv')
} else if (p$stage=='regulatory_module_analysis') {
  edges <- readtab('network.tsv');modules <- readtab('profiles.tsv',row.names=1)
  profilecols <- setdiff(colnames(modules),c('Symbol','KmeansGroup'))
  annotated <- modules[,c('Symbol','KmeansGroup',profilecols)]
  candidate <- edges[edges$score>p$minimum_edge_score,c('tf_id','target_id','score')]
  signed <- add_regulation_type(annotated,candidate,start_column=4)
  # The upstream quick-start2 documents a gene-to-module assignment table.
  # Passing a full expression table here shifts the upstream positional columns.
  labels <- modules[,'KmeansGroup',drop=FALSE]
  net <- network_analysis(signed,labels,TFFDR1=p$tf_log_fdr,TFFDR2=p$tf_log_fdr,ModuleFDR=p$module_fdr)
  saveRDS(net,file.path(out,'original-network.rds'));writeout(signed,'signed-edges.tsv')
  tf <- net$TF_module_regulation;stats <- net$Cor_TFs
  links <- list()
  for (i in seq_len(nrow(tf))) {
    target <- sub('^Group','',tf$TargetGroup[i]);sgn <- if (tf$RegulationType[i]=='Positive') 1 else -1
    adjusted <- as.numeric(stats[as.character(tf$TF[i]),paste0(if (sgn==1) 'P' else 'N','fdr',target)])
    links[[i]] <- list(tf_id=as.character(tf$TF[i]),source_module=as.character(tf$TFGroup[i]),target_module=target,sign=sgn,tf_wide_log_fdr=as.numeric(tf$LogFDR[i]),adjusted_p=adjusted)
  }
  mm <- net$intramodular_network;mlinks <- list()
  for (i in seq_len(nrow(mm))) mlinks[[i]] <- list(source_module=as.character(mm$TFGroup[i]),target_module=as.character(mm$TargetGroup[i]),sign=if (mm$Regulation[i]=='Positive') 1 else -1,mean_correlation=as.numeric(mm$Correlation[i]),p_value=as.numeric(mm$Pvalue[i]),negative_log10_adj_p=as.numeric(mm$NlogFdr[i]))
  result <- list(tf_module_links=links,module_links=mlinks,score_semantics=list(tf_wide_log_fdr='maximum negative log10 adjusted p across modules for a TF; not per-link significance',adjusted_p='original retained directional TF-to-module adjusted p',correlation='Pearson on upstream-selected smoothed bins; original add_regulation_type replaces first profile column and starts at column 4',empty_module_links='No module edge passes the specified threshold',nonfinite_log_score='JSON null when p underflows to zero'),input_edges=nrow(edges))
  write_json(result,file.path(out,'core.json'),pretty=TRUE,auto_unbox=TRUE,na='null',null='null',digits=16)
} else stop('Unknown fixed method stage')

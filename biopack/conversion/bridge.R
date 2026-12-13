# Fixed R bridge; scientific values and identities are not inferred or repaired.
suppressPackageStartupMessages(library(Matrix))
suppressPackageStartupMessages(library(jsonlite))
args <- commandArgs(TRUE)
action <- args[[1]]; source <- args[[2]]; folder <- args[[3]]
spec <- fromJSON(args[[4]], simplifyVector=FALSE)
`%or%` <- function(x,y) if(is.null(x) || length(x)==0) y else x
check <- function(x,msg) if(!isTRUE(x)) stop(msg,call.=FALSE)
save_json <- function(value,path) write_json(value,path,auto_unbox=TRUE,null="null",na="null",digits=NA,pretty=TRUE)
valid_ids <- function(x,what) {check(!is.null(x) && !anyNA(x) && !anyDuplicated(x) && all(nzchar(x)),paste(what,"must be unique, nonempty IDs"));as.character(x)}
# Matrix::writeMM formats doubles with fewer than 17 significant digits. Keep
# the binary round trip exact, including float32 values carried in R doubles.
write_matrix <- function(x,path) {
  con<-file(path,"wt");on.exit(close(con))
  writeLines(c("%%MatrixMarket matrix coordinate real general",paste(nrow(x),ncol(x),length(x@x))),con)
  cols<-rep.int(seq_len(ncol(x)),diff(x@p))
  if(length(x@x))for(start in seq.int(1L,length(x@x),by=32768L)) {
    rows<-seq.int(start,min(start+32767L,length(x@x)))
    writeLines(paste(x@i[rows]+1L,cols[rows],formatC(x@x[rows],digits=17,format="g")),con)
  }
}
read_object <- function() {
  if(grepl("\\.qs$",source,ignore.case=TRUE)) {
    check(requireNamespace("qs",quietly=TRUE),"qs package is missing from conversion image")
    qs::qread(source, use_alt_rep=FALSE, strict=TRUE, nthreads=1)
  } else readRDS(source)
}
frame_export <- function(df) {
  columns <- lapply(names(df),function(n) {
    x<-df[[n]]; check(is.atomic(x) && is.null(dim(x)),paste("Unsupported metadata column:",n))
    check(!inherits(x,c("Date","POSIXct","POSIXlt")),paste("Datetime metadata requires an explicit encoding:",n))
    kind<-if(is.factor(x))"categorical" else if(is.logical(x))"boolean" else if(is.integer(x))"int32" else if(is.numeric(x))"float64" else "object"
    y<-if(is.factor(x))as.character(x) else x
    ans<-list(name=n,dtype=kind,values=unname(as.list(y)))
    if(is.factor(x)){ans$categories<-as.list(levels(x));ans$ordered<-is.ordered(x)}
    ans
  })
  list(index=as.list(valid_ids(rownames(df),"Metadata")),index_name=attr(df,"biopack_index_name"),columns=columns)
}
frame_import <- function(file) {
  value<-fromJSON(file,simplifyVector=FALSE); ids<-unlist(value$index,use.names=FALSE)
  result<-data.frame(row.names=ids)
  attr(result,"biopack_index_name")<-value$index_name
  for(c in value$columns) {
    vals<-lapply(c$values,function(v)if(is.null(v))NA else v)
    check(c$dtype!="datetime",paste("Datetime metadata requires an explicit encoding:",c$name))
    x<-unlist(vals,use.names=FALSE)
    if(c$dtype=="categorical") x<-factor(x,levels=unlist(c$categories),ordered=isTRUE(c$ordered))
    else if(c$dtype %in% c("bool","boolean")) x<-as.logical(x)
    else if(grepl("^[iI]nt",c$dtype)) { if(all(is.na(x)|abs(as.numeric(x))<=.Machine$integer.max))x<-as.integer(x) else x<-as.numeric(x) }
    else if(grepl("^[uU]?[iI]nt|^[fF]loat",c$dtype))x<-as.numeric(x)
    check(length(x)==length(ids),"Metadata length mismatch")
    result[[c$name]]<-x
  }
  result
}
class_name <- function(x) {
  if(inherits(x,"Seurat"))"Seurat" else if(inherits(x,"SingleCellExperiment"))"SingleCellExperiment" else if(is.list(x) && identical(x$format,"biopack_matrix_1.0"))"biopack_matrix_1.0" else if(is.matrix(x)||inherits(x,"Matrix"))"matrix" else if(is.list(x))"custom_list" else class(x)[[1]]
}
if(action %in% c("inspect","export")) {
 x<-read_object(); kind<-class_name(x)
 if(kind=="Seurat") {
  check(requireNamespace("SeuratObject",quietly=TRUE),"SeuratObject is missing")
  assays<-names(x@assays); assay<-spec$assay %or% SeuratObject::DefaultAssay(x)
  check(assay %in% assays,"Selected assay is absent")
  layer_names<-SeuratObject::Layers(x[[assay]])
  if(identical(spec$layer,"X"))spec$layer<-x@misc$biopack_conversion$selected_layer %or% "counts"
  layer<-spec$layer %or% if("counts" %in% layer_names)"counts" else layer_names[[1]]
  check(layer %in% layer_names,"Selected Seurat layer is absent; split layers require explicit joining outside format conversion")
  m<-SeuratObject::LayerData(x,assay=assay,layer=layer)
  obs<-x[[]][colnames(m),,drop=FALSE]; var<-x[[assay]][[]][rownames(m),,drop=FALSE]
  attr(obs,"biopack_index_name")<-x@misc$biopack_conversion$obs_index_name
  attr(var,"biopack_index_name")<-x@misc$biopack_conversion$var_index_name
  storage<-x@misc$biopack_conversion$matrix_dtypes %or% list()
  semantics<-x@misc$biopack %or% list(); embeddings<-list()
  matrices<-list(X=m)
  for(n in layer_names) {
    v<-SeuratObject::LayerData(x,assay=assay,layer=n)
    if(identical(dimnames(v),dimnames(m)))matrices[[n]]<-v
    else if(action=="export")stop("Assay layers have different cell/feature spaces; choose an explicit reconciliation before conversion")
  }
  for(n in names(x@reductions)) {
    e<-SeuratObject::Embeddings(x[[n]])
    if(all(colnames(m) %in% rownames(e)))embeddings[[n]]<-e[colnames(m),,drop=FALSE]
  }
  omitted<-c(if(length(setdiff(assays,assay)))paste0("assay/",setdiff(assays,assay)),if(length(x@graphs))paste0("graphs/",names(x@graphs)),if(length(x@images))paste0("images/",names(x@images)))
 } else if(kind=="SingleCellExperiment") {
  check(requireNamespace("SingleCellExperiment",quietly=TRUE),"SingleCellExperiment is missing")
  layer_names<-SummarizedExperiment::assayNames(x);layer<-spec$layer %or% if("counts" %in% layer_names)"counts" else layer_names[[1]]
  check(layer %in% layer_names,"Selected assay is absent")
  matrices<-c(list(X=SummarizedExperiment::assay(x,layer)),as.list(SummarizedExperiment::assays(x)))
  m<-matrices$X;obs<-as.data.frame(SummarizedExperiment::colData(x));var<-as.data.frame(SummarizedExperiment::rowData(x))
  attr(obs,"biopack_index_name")<-S4Vectors::metadata(x)$biopack_conversion$obs_index_name
  attr(var,"biopack_index_name")<-S4Vectors::metadata(x)$biopack_conversion$var_index_name
  storage<-S4Vectors::metadata(x)$biopack_conversion$matrix_dtypes %or% list()
  semantics<-S4Vectors::metadata(x)$biopack %or% list();embeddings<-as.list(SingleCellExperiment::reducedDims(x));assays<-layer_names
  omitted<-if(length(SingleCellExperiment::altExpNames(x)))paste0("altExp/",SingleCellExperiment::altExpNames(x)) else list()
 } else if(kind=="biopack_matrix_1.0") {
  m<-x$matrix;matrices<-c(list(X=m),x$layers %or% list());obs<-x$obs;var<-x$var;semantics<-x$semantics %or% list();embeddings<-x$embeddings %or% list()
  storage<-x$conversion$matrix_dtypes %or% list()
  layer_names<-names(matrices);layer<-spec$layer %or% "X";check(layer %in% layer_names,"Selected list layer absent");matrices$X<-matrices[[layer]];m<-matrices$X;assays<-list();omitted<-list()
 } else if(kind=="matrix") {
  m<-x;matrices<-list(X=m);layer<-"X";layer_names<-"X";assays<-list();semantics<-list();embeddings<-list();omitted<-list()
  storage<-list();obs<-data.frame(row.names=colnames(m));var<-data.frame(row.names=rownames(m))
 } else if(kind=="custom_list" && action=="export") {
  field<-spec$matrix_key
  check(is.character(field)&&length(field)==1&&field %in% names(x),"Select a top-level numeric matrix field from the inspected object")
  m<-x[[field]];check(is.matrix(m)||inherits(m,"Matrix"),"Selected list field is not a matrix")
  check(spec$axis %in% c("observations_by_features","features_by_observations"),"Specify matrix direction")
  if(spec$axis=="observations_by_features")m<-t(m)
  obs<-if(!is.null(spec$obs_key)&&nzchar(spec$obs_key))as.data.frame(x[[spec$obs_key]]) else data.frame(row.names=colnames(m))
  var<-if(!is.null(spec$var_key)&&nzchar(spec$var_key))as.data.frame(x[[spec$var_key]]) else data.frame(row.names=rownames(m))
  check(identical(rownames(obs),colnames(m))&&identical(rownames(var),rownames(m)),"Metadata IDs or order do not match selected matrix")
  storage<-list();matrices<-list(X=m);layer<-field;layer_names<-field;assays<-list();semantics<-list();embeddings<-list()
  omitted<-setdiff(names(x),c(field,spec$obs_key,spec$var_key))
 } else {
  check(action=="inspect","Unsupported R object; supply an explicit standard mapping")
  fields<-if(is.list(x))lapply(names(x),function(n)list(name=n,class=as.list(class(x[[n]])),shape=as.list(dim(x[[n]])))) else list()
  save_json(list(format=tolower(tools::file_ext(source)),object_class=kind,fields=fields,layers=list(),axis="unknown",semantics=list()),file.path(folder,"inspection.json"))
  quit(status=0)
 }
 valid_ids(rownames(m),"Feature");valid_ids(colnames(m),"Observation")
 if(action=="inspect") {
  save_json(list(format=tolower(tools::file_ext(source)),object_class=kind,shape=as.list(rev(dim(m))),axis="features_by_observations",
    assays=as.list(assays),layers=as.list(layer_names),obs_columns=as.list(names(obs)),var_columns=as.list(names(var)),semantics=semantics,
    omitted_components=as.list(omitted),id_status="unique"),file.path(folder,"inspection.json"))
  quit(status=0)
 }
 if(length(omitted))check(isTRUE(spec$allow_omissions),paste("Explicit consent needed for unmapped components:",paste(omitted,collapse=", ")))
 save_json(frame_export(obs),file.path(folder,"obs.json"));save_json(frame_export(var),file.path(folder,"var.json"))
 records<-list();i<-0L
 for(n in names(matrices)) {
  filename<-paste0("matrix-",i,".mtx");v<-as(t(matrices[[n]]),"CsparseMatrix");check(all(is.finite(v@x)),"Non-finite matrix values")
  dtype<-storage[[if(n=="X")layer else n]] %or% "float64"
  write_matrix(v,file.path(folder,filename));records[[n]]<-list(file=filename,dtype=dtype);i<-i+1L
 }
 em<-list();i<-0L
 for(n in names(embeddings)) {filename<-paste0("embedding-",i,".csv");write.table(embeddings[[n]],file.path(folder,filename),sep=",",row.names=FALSE,col.names=FALSE,quote=FALSE);em[[n]]<-filename;i<-i+1L}
 save_json(list(version="1.0.1",axis="observations_by_features",shape=as.list(rev(dim(m))),selected_layer=layer,semantics=semantics,
                matrices=records,embeddings=em,omitted_components=as.list(omitted)),file.path(folder,"manifest.json"))
} else if(action=="import") {
 manifest<-fromJSON(file.path(folder,"manifest.json"),simplifyVector=FALSE)
 obs<-frame_import(file.path(folder,"obs.json"));var<-frame_import(file.path(folder,"var.json"))
 matrices<-lapply(manifest$matrices,function(record){check(basename(record$file)==record$file,"Invalid matrix path");m<-as(t(readMM(file.path(folder,record$file))),"CsparseMatrix");dimnames(m)<-list(rownames(var),rownames(obs));m})
 storage<-lapply(manifest$matrices,function(record)record$dtype %or% "float64")
 embeddings<-lapply(manifest$embeddings,function(file){check(basename(file)==file,"Invalid embedding path");m<-as.matrix(read.csv(file.path(folder,file),header=FALSE));rownames(m)<-rownames(obs);m})
 object_type<-spec$output_object %or% "standard_list"
 if(object_type=="seurat") {
  check(requireNamespace("SeuratObject",quietly=TRUE),"SeuratObject is missing")
  check(identical(manifest$semantics$scale,"raw_counts") || "counts" %in% names(matrices),"Seurat output requires an explicitly declared counts matrix/layer")
  counts<-if("counts" %in% names(matrices))matrices$counts else matrices$X
  x<-SeuratObject::CreateSeuratObject(counts=counts,assay=spec$output_assay %or% "RNA",meta.data=obs,min.cells=0,min.features=0)
  check(identical(rownames(x),rownames(var))&&identical(colnames(x),rownames(obs)),"Seurat would rename IDs; choose standard_list or sce instead")
  assay<-SeuratObject::DefaultAssay(x)
  if(ncol(var))x[[assay]]<-SeuratObject::AddMetaData(x[[assay]],var)
  for(n in setdiff(names(matrices),c("X","counts")))SeuratObject::LayerData(x,assay=assay,layer=n)<-matrices[[n]]
  SeuratObject::LayerData(x,assay=assay,layer="biopack_selected")<-matrices$X
  for(n in names(embeddings)) {e<-embeddings[[n]];key<-paste0("BP",which(names(embeddings)==n),"_");colnames(e)<-paste0(key,seq_len(ncol(e)));x[[n]]<-SeuratObject::CreateDimReducObject(embeddings=e,key=key,assay=assay)}
  x@misc$biopack<-manifest$semantics
  storage$biopack_selected<-storage$X
  if(is.null(storage$counts))storage$counts<-storage$X
  x@misc$biopack_conversion<-list(selected_layer="biopack_selected",matrix_dtypes=storage,obs_index_name=attr(obs,"biopack_index_name"),var_index_name=attr(var,"biopack_index_name"))
 } else if(object_type=="sce") {
  check(requireNamespace("SingleCellExperiment",quietly=TRUE),"SingleCellExperiment is missing")
  x<-SingleCellExperiment::SingleCellExperiment(assays=matrices,colData=obs,rowData=var,reducedDims=embeddings)
  S4Vectors::metadata(x)$biopack<-manifest$semantics
  S4Vectors::metadata(x)$biopack_conversion<-list(matrix_dtypes=storage,obs_index_name=attr(obs,"biopack_index_name"),var_index_name=attr(var,"biopack_index_name"))
 } else {
  check(object_type=="standard_list","Choose standard_list, seurat or sce")
  x<-list(format="biopack_matrix_1.0",matrix=matrices$X,layers=matrices[setdiff(names(matrices),"X")],obs=obs,var=var,semantics=manifest$semantics,embeddings=embeddings,conversion=list(matrix_dtypes=storage))
 }
 if(grepl("\\.qs$",spec$output_path))qs::qsave(x,spec$output_path,preset="high",nthreads=1) else saveRDS(x,spec$output_path,compress="gzip")
} else stop("Unknown action")

for (file in list.files('/upstream/inst/extdata',pattern='\\.rda$',full.names=TRUE)) {
  env <- new.env()
  names <- load(file,envir=env)
  cat('\nFILE ',basename(file),'\n',sep='')
  for (name in names) {
    value <- get(name,envir=env)
    cat('OBJECT ',name,' CLASS ',paste(class(value),collapse=','),' DIM ',paste(dim(value),collapse='x'),'\n',sep='')
    if (is.data.frame(value)) cat('COLUMNS ',paste(colnames(value),collapse=','),'\n')
    if (isS4(value)) cat('SLOTS ',paste(slotNames(value),collapse=','),'\n')
  }
}

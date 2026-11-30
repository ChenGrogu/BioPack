# Direct original Signac API, independent of any BioPack analysis adapter.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==3L, as.character(packageVersion('Signac'))=='1.14.0')
cells <- read.delim(args[[2]],colClasses='character',check.names=FALSE)
stopifnot(!anyDuplicated(cells$object_id),!anyDuplicated(cells$source_barcode))
# NULL is the documented full-file mode; do not use a line-count approximation.
native <- Signac::CountFragments(fragments=args[[1]],cells=cells$source_barcode,max_lines=NULL,verbose=TRUE)
position <- match(cells$source_barcode,native$CB)
stopifnot(!anyNA(position))
native <- native[position,,drop=FALSE]
stopifnot(identical(as.character(native$CB),cells$source_barcode))
out <- data.frame(object_id=cells$object_id,source_barcode=native$CB,
                  n_fragments=native$frequency_count,readpair_support=native$reads_count,
                  short_fragments=native$nucleosome_free,mononucleosomal_fragments=native$mononucleosomal,
                  stringsAsFactors=FALSE)
# Signac1.14's native group.cpp defines short L<147 and mono147<L<294.
# Its read_count sums readSupport, which the producer defines as read pairs.
out$nucleosome_ratio <- ifelse(out$short_fragments>0,out$mononucleosomal_fragments/out$short_fragments,NA_real_)
out$ratio_status <- ifelse(out$short_fragments>0,'defined','zero_short_fragment_denominator')
stopifnot(all(out$n_fragments>0),all(out$readpair_support>=out$n_fragments),
          all(out$short_fragments+out$mononucleosomal_fragments<=out$n_fragments))
write.table(out,file=args[[3]],sep='\t',quote=FALSE,row.names=FALSE,na='')

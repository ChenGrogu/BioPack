"""R installation recipe from a verified source archive, without algorithm edits."""
import json
from pathlib import Path
import re
from .oci import digest

INSTALL = r'''
library(jsonlite)
config <- fromJSON('/opt/biopack-install/source.json')
options(repos=BiocManager::repositories())
source <- '/opt/biopack-install/method.tar.gz'
if (!is.null(config$subdirectory) && nzchar(config$subdirectory)) {
    staging <- tempfile('source-'); dir.create(staging)
    untar(source,exdir=staging)
    roots <- list.dirs(staging,full.names=TRUE,recursive=FALSE)
    if (length(roots)!=1) stop('Expected one source archive root')
    source <- file.path(roots[[1]],config$subdirectory)
    if (!file.exists(file.path(source,'DESCRIPTION'))) stop('Source subdirectory has no DESCRIPTION')
}
remotes::install_local(source, dependencies=NA,
                      upgrade='never', quiet=FALSE, force=TRUE)
actual <- packageDescription(config$package)$Version
if (nzchar(config$version) && actual != config$version) stop('Installed R version differs from pinned source')
packages <- as.data.frame(installed.packages()[,c('Package','Version','LibPath')],stringsAsFactors=FALSE)
write_json(list(package=config$package,version=actual,R=R.version.string,packages=packages),
           '/opt/biopack-install/software-inventory.json',auto_unbox=TRUE,pretty=TRUE)
'''

PROBE = r'''
library(jsonlite)
config <- fromJSON('/opt/biopack-install/source.json')
suppressPackageStartupMessages(library(config$package,character.only=TRUE))
inventory <- fromJSON('/opt/biopack-install/software-inventory.json')
inventory$meaning <- 'Offline R namespace check; scientific analysis and standard interface are not validated'
cat(toJSON(inventory,auto_unbox=TRUE), '\n')
'''


def recipe(software, base):
    src=software['source'];package=src['package'];version=src.get('selected_version') or ''
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*',package):raise ValueError('Invalid R package name')
    archive=Path(src['source_archive'])
    if digest(archive)!=src['source_archive_sha256']:raise ValueError('R source archive changed')
    subdirectory=src.get('source_subdirectory','')
    if subdirectory:
        from .subdirectory import safe_subdirectory
        safe_subdirectory(subdirectory)
    dockerfile='\n'.join([f'FROM {base}','USER root','WORKDIR /opt/biopack-install',
        'COPY source.json install.R probe.R ./',
        'RUN --mount=type=bind,source=method.tar.gz,target=/opt/biopack-install/method.tar.gz Rscript install.R',
        'ENV HOME=/tmp TMPDIR=/tmp','WORKDIR /work','USER 65532:65532','ENTRYPOINT []','CMD ["Rscript"]',''])
    files={'Dockerfile':dockerfile,'method.tar.gz':archive,'source.json':json.dumps({'package':package,'version':version,'subdirectory':subdirectory}),
            'install.R':INSTALL,'probe.R':PROBE}
    from .runtime_assets import resources,cache_config,R_STARTUP
    config=cache_config(src,resources(src))
    if config:
        files['cache-resources.json']=json.dumps(config)
        files['resource-startup.R']=R_STARTUP
        files['Dockerfile']=dockerfile.replace('ENV HOME=/tmp TMPDIR=/tmp',
            'COPY cache-resources.json resource-startup.R ./\nENV R_PROFILE_USER=/opt/biopack-install/resource-startup.R\nENV HOME=/tmp TMPDIR=/tmp')
    return files

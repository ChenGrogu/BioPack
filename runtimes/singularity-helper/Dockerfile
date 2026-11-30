FROM biopack/sif-builder:1.5.5
USER 0
COPY singularity.deb /tmp/singularity.deb
RUN echo '94971e1f2979d77927cc9a098362ee38aad8dc338cb6da51413d545b1bed15aa  /tmp/singularity.deb' | sha256sum -c -
# Ubuntu package metadata names libfuse3-3; Debian trixie names its library
# libfuse3-4. Extract the pinned vendor binaries into this dedicated helper.
# The non-FUSE unsquash execution path is tested; do not claim FUSE support.
RUN dpkg-deb -x /tmp/singularity.deb / && rm /tmp/singularity.deb && singularity --version
USER 65532:65532
ENV HOME=/tmp SINGULARITY_TMPDIR=/tmp SINGULARITY_CACHEDIR=/tmp/cache
ENTRYPOINT ["singularity"]

FROM python:3.11-slim
USER 0
COPY apptainer.deb /tmp/apptainer.deb
RUN echo '82a6e5ead21d3e19de522a9e0bbeb59958323e316dc9d019a128b0cc8e99d863  /tmp/apptainer.deb' | sha256sum -c -
RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/debian.sources && apt-get update && apt-get install -y --no-install-recommends /tmp/apptainer.deb squashfs-tools uidmap fuse3 && rm -rf /var/lib/apt/lists/* /tmp/apptainer.deb
RUN groupadd --gid 65532 biopack && useradd --uid 65532 --gid 65532 --home-dir /tmp --no-create-home biopack
USER 65532:65532
ENV HOME=/tmp APPTAINER_TMPDIR=/tmp APPTAINER_CACHEDIR=/tmp/cache
ENTRYPOINT ["apptainer"]

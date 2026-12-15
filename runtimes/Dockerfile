ARG BASE_IMAGE=python:3.11-slim
FROM ${BASE_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BIOPACK_ROOT=/opt/biopack HOME=/work XDG_CACHE_HOME=/cache NUMBA_CACHE_DIR=/cache/numba
WORKDIR /opt/biopack
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/debian.sources && apt-get update && apt-get install -y --no-install-recommends r-base-core r-bioc-edger=4.4.2+dfsg-1 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY biopack ./biopack
COPY task_specs ./task_specs
COPY data_types ./data_types
COPY taxonomy ./taxonomy
COPY tools ./tools
COPY extensions ./extensions
COPY interfaces ./interfaces
COPY agent ./agent
COPY examples ./examples
COPY docs/core-interfaces.md docs/output-semantics.md ./docs/
RUN pip install --no-deps . && mkdir -p /work /cache /outputs && chmod 777 /work /cache /outputs
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["biotool"]

# Container runtime build assets

The core Dockerfile is built by `biopack build`. It does not require the optional helper installers below.

SIF can use a site-installed Apptainer/SingularityCE. To build the optional Docker helpers, obtain the Linux amd64 DEB installers from the official [Apptainer releases](https://github.com/apptainer/apptainer/releases) and [SingularityCE releases](https://github.com/sylabs/singularity/releases). They are not stored in Git.

| Local build asset | Version | SHA256 required by Dockerfile |
|---|---|---|
| `sif-builder/apptainer.deb` | 1.5.5 | `82a6e5ead21d3e19de522a9e0bbeb59958323e316dc9d019a128b0cc8e99d863` |
| `singularity-helper/singularity.deb` | 4.6.0 | `94971e1f2979d77927cc9a098362ee38aad8dc338cb6da51413d545b1bed15aa` |

Do not bypass a checksum mismatch. With the exact installers present, run from the repository root:

```bash
docker build -t biopack/sif-builder:1.5.5 runtimes/sif-builder
docker build -t biopack/singularity-helper:4.6.0 runtimes/singularity-helper
```

These helpers provide SIF tooling inside Docker. Passing a helper check is distinct from direct SIF execution on an HPC host. See [runtime configuration](../docs/studio-r10-guide.zh-CN.md).

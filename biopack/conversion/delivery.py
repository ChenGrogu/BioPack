"""Add versioned conversion entry points to new deliveries, without changing methods."""
import json,os,shutil
from pathlib import Path
from biopack.common import sha256,read_json,write_json


def attach(root):
    root=Path(root);source=Path(__file__).parent;dest=root/'conversion';dest.mkdir(exist_ok=True)
    shutil.copyfile(source/'launcher.py',root/'convert.py');shutil.copyfile(source/'run_formats.py',root/'run-formats.py')
    scripts=[]
    for name in ('engine.py','bridge.R'):
        shutil.copyfile(source/name,dest/name);scripts.append({'path':name,'sha256':sha256(dest/name)})
    path=Path(os.environ.get('BIOPACK_CONVERSION_CONFIG',source/'runtime.json'))
    cfg=read_json(path) if path.is_file() else {}
    # Never copy controller-only paths or tokens into a delivery/build context.
    public={k:cfg[k] for k in ('version','image_id','docker_archive_sha256','sif_sha256','packages') if k in cfg}
    public.update(scripts=scripts,docker_archive='conversion.docker.tar',sif='conversion.sif',
                  component_status='external_versioned_component' if cfg.get('image_id') else 'not_prepared')
    write_json(dest/'runtime.json',public)
    write_json(root/'conversion.json',{'version':'1.0.0','formats':['csv','tsv','h5ad','rds','qs'],'component':public,
        'scope':'Selected matrix, matching layers, numeric embeddings, aligned observation and feature metadata; unmapped components need explicit consent',
        'automatic_normalization':False,'method_interface_unchanged':True})
    (root/'CONVERSION.md').write_text('''# Matrix formats

All new deliveries include fixed conversion scripts and standard launchers.
Install the shared, versioned conversion component once (Docker archive or SIF),
then select its directory with `--component`. Analysis still uses the original
method image and its unchanged input/output checks. No model is needed offline.

```bash
python3 convert.py inspect --input /data/input.rds --output /results/structure.json --component /opt/biopack-conversion
python3 convert.py convert --input /data/input.qs --spec /data/mapping.json --output /results/h5ad --component /opt/biopack-conversion
python3 run-formats.py --request /data/job.json --formats /data/formats.json --output /results/run1 --component /opt/biopack-conversion
```

Add `--runtime singularity` or `--runtime apptainer` to use the component SIF.
`mapping.json` declares output_format, selected layer, matrix direction and
scientific semantics. Plain tables require an explicit ID column; nonstandard
tables/list objects require explicit field mappings. Never relabel normalized
expression as raw counts. Seurat and SingleCellExperiment are supported as RDS
and QS objects. QS refers to the original qs format, not qs2.

Example mapping: `{"output_format":"h5ad","layer":"counts","axis":"features_by_observations"}`.

`formats.json` has `inputs` keyed by the request role, each with path, sha256,
spec (conversion mapping), and optional output_layer to explicitly name the
selected matrix in the resulting h5ad. The frozen request must describe its
required h5ad representation. Example:

```json
{"inputs":{"matrix":{"path":"counts.csv","sha256":"REPLACE_WITH_ACTUAL_SHA256","output_layer":"counts","spec":{"axis":"observations_by_features","id_column":"cell_id","layer":"X"}}},"outputs":[]}
```

Optional outputs are `{"path":"analysis.h5ad","spec":{"output_format":"rds","output_object":"standard_list","allow_omissions":false}}`.
Keep original result files. CSV exports include metadata JSON and companion.h5ad.
Arbitrary R objects, split assay spaces, graphs, raw and unstructured components
are not silently flattened. The conversion receipt lists omissions and storage
changes. Biological identities and data scale remain user/source declarations.
''',encoding='utf8')
    return ['convert.py','run-formats.py','conversion.json','CONVERSION.md','conversion/runtime.json','conversion/engine.py','conversion/bridge.R']

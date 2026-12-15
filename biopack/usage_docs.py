"""Generate truthful usage documents from the selected frozen interface."""
import json
from biopack.common import write_json
from biopack.interfaces.registry import interface_scope
from biopack.interfaces.snapshot import snapshot


SLURM = '''#!/usr/bin/env bash
# Edit partition/account/QOS and resource limits for your site before submitting.
# Example: sbatch --cpus-per-task=4 --mem=8G --time=01:00:00 run-slurm.sh /bundle/bundle.json /data/job.json /results/job1 singularity
set -euo pipefail
if [ "$#" -lt 3 ]; then
  echo "Usage: sbatch [site options] run-slurm.sh BUNDLE_JSON REQUEST_JSON OUTPUT_DIR [singularity|apptainer]" >&2
  exit 2
fi
bundle_json="$1"
bundle_dir="$(dirname -- "$bundle_json")"
request_json="$2"
output_dir="$3"
runtime="${4:-singularity}"
case "$runtime" in singularity|apptainer) ;; *) echo "Select singularity or apptainer" >&2; exit 2 ;; esac
# Site modules must be loaded by the operator. The request's execution resources
# must fit this allocation; this script does not rewrite scientific requests.
python3 - "$request_json" <<'PY'
import json, os, sys
with open(sys.argv[1], encoding='utf-8') as stream: request=json.load(stream)
cpus=int(os.environ.get('SLURM_CPUS_PER_TASK','1'))
needed=request['execution']['cpus']
if needed>cpus: raise SystemExit(f'Request requires {needed} CPUs; Slurm allocation provides {cpus}')
memory=os.environ.get('SLURM_MEM_PER_NODE')
if memory and request['execution']['memory_mb']>int(memory): raise SystemExit('Request memory exceeds Slurm node allocation')
PY
exec python3 "$bundle_dir/run.py" --bundle "$bundle_json" --request "$request_json" --output "$output_dir" --runtime "$runtime"
'''


def prepare_usage(root,bundle):
    with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
        spec=snapshot(bundle['contract_id'])
    write_json(root/'input-output-specification.json',spec)
    lines=[f"# {bundle['tool']['tool_id']}: data interface",'',f"Interface: `{bundle['contract_id']}`",'',
        'The source version, original entrypoint, image identity and each validation outcome are recorded in bundle.json.',
        'Use the exact interface below. A shared file extension is insufficient for method interchangeability.','',
        '## Required input roles','']
    required=set(spec['input_schema'].get('required',[]))
    for role,schema in spec['input_schema'].get('properties',{}).items():
        fields={k:v.get('const',v.get('enum')) for k,v in schema.get('properties',{}).items() if 'const' in v or 'enum' in v}
        lines += [f"- `{role}` ({'required' if role in required else 'optional'}): "+json.dumps(fields,ensure_ascii=False)]
    lines += ['', '## Input, parameter and output definitions','',
        'See input-output-specification.json for complete schemas, units, identities, semantic rules and registered validators.',
        'Input paths are relative to the request file. Preserve IDs and explicitly declare matrix scale, modality, sample/replicate identity and reference versions.',
        'Missing metadata, measured pairing and biological replicates cannot be manufactured by format conversion.',
        'Read result.json first; inspect status, output paths/checksums and provenance.json. A zero exit status alone is not a scientific fidelity result.', '',
        '## Execution','', '```bash',
        'python3 run.py --request /data/job.json --output /results/docker-01 --runtime docker',
        'python3 run.py --request /data/job.json --output /results/sif-01 --runtime singularity',
        'python3 run.py --request /data/job.json --output /results/apptainer-01 --runtime apptainer',
        'sbatch --cpus-per-task=4 --mem=8G --time=01:00:00 run-slurm.sh /bundle/bundle.json /data/job.json /results/slurm-01 singularity',
        '```','', 'SIF commands require an actually exported SIF and a compatible runtime. Adjust scheduler options to your site and to the request resources. GPU requests require a GPU allocation.',
        'run-slurm.sh is an operator-editable submission template, not evidence of validation on Slurm/HPC. Runtime flags and validation rules are not weakened.',
        'For conversion, use BioPack My data (h5ad/CSV/TSV). For multi-method preparation, select methods sharing this exact interface and validate the same request against each.','']
    if bundle.get('image_format')=='sif':
        lines=[l for l in lines if '--runtime docker' not in l]
    elif bundle.get('image_format')=='docker':
        lines=[l for l in lines if not l.startswith(('sbatch ','SIF commands','run-slurm.sh')) and not any(s in l for s in ('--runtime singularity','--runtime apptainer'))]
    (root/'INPUT_OUTPUT.md').write_text('\n'.join(lines),encoding='utf-8')
    if bundle.get('image_format')=='docker':
        return ['INPUT_OUTPUT.md','input-output-specification.json']
    (root/'run-slurm.sh').write_text(SLURM,encoding='utf-8',newline='\n')
    return ['INPUT_OUTPUT.md','input-output-specification.json','run-slurm.sh']

import ast
import json
from pathlib import Path
import re
import shutil
from packaging.requirements import Requirement
from biopack.common import ROOT,contract,read_json,write_json,require,sha256
from biopack.packaging.schemas import GENERATION
from biopack.packaging.sources import download
from biopack.interfaces.registry import schema_value, active_config

INSTALL_PROGRAMS = ('python', 'python3', 'pip', 'Rscript', 'R', 'make', 'cmake')

def verify_generation(generated,capability=None):
    require(not generated['algorithm_modified'],'E_ALGORITHM_MODIFIED','Core algorithm changes cannot count as automatic packaging')
    try: tree=ast.parse(generated['adapter_python'])
    except SyntaxError as exc: raise ValueError(f'Generated adapter syntax: {exc}')
    require(any(isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name=='run' for x in tree.body),'E_ADAPTER','Adapter must define run(request, loaded, output)')
    for node in ast.walk(tree):
        if isinstance(node,ast.Import): names=[n.name for n in node.names]
        elif isinstance(node,ast.ImportFrom): names=[node.module or '']
        else: continue
        require(not any(n.startswith(('biopack.methods','biopack.packaging')) for n in names),'E_ADAPTER','Generated adapter cannot reuse a prewritten scientific adapter or packaging agent')
    for item in generated['supporting_files']:
        path=Path(item['path']); require(not path.is_absolute() and '..' not in path.parts and path.parts[0]=='helpers' and path.suffix in ('.py','.R','.sh','.json'),'E_ADAPTER','Supporting files must be helpers/*.py/.R/.sh/.json')
    for text in generated['pip_requirements']:
        req=Requirement(text)
        require(req.url is None and any(s.operator=='==' and '*' not in s.version for s in req.specifier),'E_DEPENDENCIES','Generated pip requirements need exact version pins and no direct URLs')
    if capability:
        if capability.get('native_python_binding'):
            from biopack.packaging.native_python import verify_inventory_files
            verify_inventory_files(generated,capability['native_python_binding'])
        pins={Requirement(x).name.lower().replace('_','-'):Requirement(x) for x in generated['pip_requirements']}
        for raw in capability['environment']['pip']:
            expected=Requirement(raw); key=expected.name.lower().replace('_','-')
            resolved=[s.version for s in pins[key].specifier if s.operator=='==' and '*' not in s.version] if key in pins else []
            require(expected.url is None and len(resolved)==1 and expected.specifier.contains(resolved[0]) and expected.extras<=pins[key].extras,'E_DEPENDENCIES','Resolved dependency pin does not satisfy discovered source constraint: '+raw)
    for package in generated['apt_packages']:
        require(re.fullmatch('[a-z0-9][a-z0-9+.:=~_-]*',package),'E_DEPENDENCIES','Invalid apt package token')
    for index, cmd in enumerate(generated['install_commands']):
        require(cmd and cmd[0] in INSTALL_PROGRAMS and all(isinstance(x,str) and '\x00' not in x for x in cmd),
                'E_DEPENDENCIES', f'Invalid installation argv at install_commands[{index}]. '
                f'Use a nonempty argument list starting with one of {", ".join(INSTALL_PROGRAMS)}; '
                'all arguments must be strings without NUL bytes. For directory creation use '
                'Python pathlib or R dir.create via an allowed interpreter; shell commands are not accepted.')

def generate(model,capability,source_report,feedback=None,previous=None):
    from biopack.packaging.contracts import verify_plan
    from biopack.packaging.evidence import source_context
    require(capability.get('execution_plan'),'E_CONTRACT_PLAN','New generation requires an evidence-backed interface mapping; reclassify historical proposals')
    verify_plan(capability['execution_plan'],source_report)
    spec=contract(capability['contract_id'])
    sources=source_context(source_report,capability['entrypoint']+' '+capability['name']+' parameters installation',source_ids=capability['source_ids'],max_chars=90000)
    api='''Adapter MUST define run(request, loaded, output) returning (core_descriptor, transformations_list).
loaded is the trusted validator's return: each h5ad role is (AnnData, selected X/layer); typed table roles are pandas DataFrames.
For declarative CSV/TSV RNA types, loaded[role] is (TableAxes, None); TableAxes.path points to the validated original table, .obs contains declared metadata and .var_names contains ordered feature IDs. Read the declared feature_columns from that file inside the container. No counts/scale conversion is implicit. For model_bundle ZIP, loaded[role] is (TableAxes, manifest); never assume serialized checkpoints are already loaded. Model loading belongs inside the original method container. A model output ZIP must follow the versioned model_bundle manifest, including checkpoint, configuration, feature order and hashes.
For the bulk_atac_paired_alignment data type, loaded[role] is a mapping with path (Path) plus inspected header metadata. For reference_chromosome_sizes, it is a mapping with path and sizes (chromosome-to-integer-length mapping). Use the documented path to call the original CLI; do not treat these mappings as h5ad objects or table rows.
output is a pathlib.Path. Write core.tsv or core.h5ad within it. core_descriptor has path (relative filename), format, semantic_type and sha256.
Use from biopack.common import sha256, require when needed; do NOT import biopack.methods or reimplement the scientific method.
The require signature is require(condition, error_code, message); all three arguments are required.
Distinguish schema const/enum restrictions and original-method prerequisites from free provenance text. Do not invent a required normalization string from a prose example; inspect actual bounded request descriptors in repair feedback and preserve scientific scale checks. For R package versions use R numeric-version semantics (dot/hyphen separators), not literal spelling equality. Record the exit status and log location of original CLI/R subprocess calls; do not replace a missing native exit status with the outer container status.
Call the original package entry described by source evidence. Preserve input identity/order. Sparse handling must be deliberate.
Do not hard-code example row/feature counts or fixed sample identities as mandatory inputs. Accept varying legal dimensions under the frozen public interface and original algorithm prerequisites; report an explicit method restriction if necessary instead of claiming general request interchangeability.
Original input and asset mounts are already read-only. Do not chmod/chown those mounts. Adapter scratch/output files may be on a host-backed filesystem that does not permit POSIX mode changes; do not require chmod for ordinary interchange files or change algorithm settings to work around a filesystem failure.
parameters must use exact names from contract; do not require new fields. No request-dependent shell expressions, no internet at runtime.
Assets are available at /assets/<filename>. Source copies are /opt/biopack/sources/<source_id>.
Supporting files are installed at /opt/biopack/helpers; call with absolute container path.
Each supporting_files[].path MUST be a relative helpers/filename.py, .R, .sh or .json path, never an absolute installation path.
Core schema and field semantics MUST be respected. Annotation score may be null with score_kind='not_available'.
Do not invent row values or use fixed test results. Seed from requested algorithm parameter/execution.
Use packaging_context.base_environment for measured installed bridge versions; absent inventory means unknown, never assume a package is installed.
Specify exact pip requirements for original method; use no install_commands if PyPI packages suffice.
Satisfy EVERY constraint from capability.environment.pip with exact installation pins, including dependencies used only by package imports. Never replace a source/user exact pin. For version ranges, you may change the chosen exact installation version within that range during packaging repairs; generated transitive pins are resolution choices, not new immutable source requirements.
Do not assume repository is installed just because its source is copied. Do not install unpinned latest dependencies.
Validation examples/expected results are deliberately not provided. Frozen validators are read-only.
Use baseline schema output types exactly; do not edit protocol or validator code. Document every conversion.'''
    api += '\ninstall_commands are argument arrays, never shell strings. The only permitted first arguments are '+', '.join(INSTALL_PROGRAMS)+'. Use Python pathlib or R dir.create for installation directories instead of a standalone mkdir command. Source and helper installation paths given here are the actual builder paths; earlier source text or user examples do not override them.'
    if capability.get('python_environment')=='isolated':
        api=api.replace('/opt/biopack/','/opt/biopack-isolated/')
        from biopack.packaging.dependencies import ISOLATED_PROTOCOL_REQUIREMENTS
        api+='\nIMPORTANT: This job uses a fresh isolated Python venv. The inherited scientific base packages listed above are NOT active. Protocol defaults are '+json.dumps(ISOLATED_PROTOCOL_REQUIREMENTS)+'. Explicit paper/package pins override them. Preserve all paper version requirements. Add exact compatible pins for transitive packages where the historical implementation requires them. All python/pip install commands and biotool use this venv; no need to install biopack as a pip distribution.'
    payload={'instruction':api+' For a declarative interface, interface_definition defines exact public fields, output filename, both identity axes and required uns.biopack semantic_type/unit. Preserve sparse inputs unless explicitly recording the original algorithm densification.','capability':capability,'spec':spec,'input_schema':schema_value(spec['input_schema']),'parameters_schema':schema_value(spec['parameter_schema']),'output_schema':schema_value(spec['output_schema']),'output_semantics':(ROOT/'docs/output-semantics.md').read_text(encoding='utf-8'),'sources':sources}
    payload['shared_data_schemas']={p.name:read_json(p) for p in (ROOT/'data_types').glob('*.schema.json')}
    payload['serialization_note']='JSON-encode Python source only once. CSV delimiter must be one tab character at Python runtime, not a two-character backslash+t string. Output extension does not determine delimiter.'
    payload['retrieval_policy']={'method':'version_filtered_lexical','text_budget_chars':90000,'version_fallback':False}
    payload['frozen_execution_plan']=capability['execution_plan']
    from biopack.packaging.native_python import protocol
    payload['execution_protocol']=protocol()
    from biopack.packaging.execution_context import semantics
    payload['execution_semantics']=semantics()
    if capability.get('packaging_context'):
        payload['packaging_context']=capability['packaging_context']
    if capability.get('native_python_binding'):
        payload['instruction']+=' Original-method requirements in capability.environment.pip belong to the measured native interpreter in packaging_context.native_python. Use capability.native_python_binding.requirements as the exact measured pins in pip_requirements, satisfying every original declared constraint: the builder verifies them in that interpreter and does not install them in the bridge. Do not reinstall or alter that native environment. Use its explicit executable with -I in a subprocess and declared sparse interchange. The builder supplies immutable /opt/biopack/native-python-binding.json with executable, python, packages and verified_requirements. Read this controller-owned file for inventory/version checks; do not hand-copy the full inventory into generated JSON or Python literals. Native inventory JSON with any mismatched measured version is rejected before building. Preserve the public goal and execution.seed. Native metadata alone is not proof of successful analysis.'
    payload['instruction']+=' Implement the frozen execution plan, including exact public-to-original bindings and declared transformations. Never change a mapping, infer missing counts/pairing or weaken constraints in response to a failed test. Failure to implement this plan is an incompatible capability, not permission to change its scientific objective.'
    if feedback: payload.update(repair_feedback=feedback,previous=previous,repair_policy='Fix packaging/API/format issues only; never change the scientific objective or claim unexecuted success.')
    result=model.ask('repair' if feedback else 'generate',payload,GENERATION); verify_generation(result,capability); return result

def make_context(folder,capability,generated,source_report,base_image,target=None,environment_reuse=None,*,sif=False):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=False)
    for directory in ('biopack','task_specs','data_types','taxonomy','interfaces'):
        shutil.copytree(ROOT/directory,folder/directory,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if (ROOT/'extensions').exists(): shutil.copytree(ROOT/'extensions',folder/'extensions')
    write_json(folder/'interfaces/active.json',active_config())
    # Core code/validators are copied by the controller, never by model-provided paths.
    (folder/'generated_adapter.py').write_text(generated['adapter_python'],encoding='utf-8')
    for item in generated['supporting_files']:
        p=folder/item['path']; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(item['content'],encoding='utf-8')
    for source in source_report['sources']:
        if source['source_id'] in capability['source_ids'] and source.get('source_dir'):
            source_root=Path(source['source_dir']).resolve()
            for entry in source.get('files',[]):
                original=(source_root/entry['path']).resolve()
                require(original.is_relative_to(source_root) and original.is_file() and sha256(original)==entry['sha256'],'E_FROZEN','Captured source file changed: '+entry['path'])
                dest=folder/'sources'/source['source_id']/entry['path']
                require(dest.resolve().is_relative_to((folder/'sources').resolve()),'E_FROZEN','Captured source escapes build context')
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(original,dest)
    packages=generated['pip_requirements']; version='source-snapshot'
    native=capability.get('native_python_binding');native_packages=[]
    if native:
        from biopack.packaging.native_python import probe,checked_requirements,split_requirements
        from biopack import process as transport
        info=json.loads(transport.check_output(['docker','image','inspect',base_image],text=True,timeout=30))[0]
        require(info['Id']==native['image_id'],'E_IMAGE','Native environment belongs to another base image')
        measured=probe(native['image_id'],native['executable'])
        require(measured['python']==native['python'],'E_ENVIRONMENT','Native Python version changed')
        checked_requirements(native['requirements'],measured)
        packages,native_packages=split_requirements(packages,native)
    # Generated packages can include several libraries; original versions are also captured by pip freeze.
    record={'tool_id':capability['capability_id'],'contract_id':capability['contract_id'],'adapter':'generated_adapter:run','adapter_version':'0.2.0','package':'biopack','version':version,'original_entrypoint':capability['entrypoint'],'source':{'source_ids':capability['source_ids'],'snapshots':[{k:s.get(k) for k in ('source_id','original','commit','snapshot_sha256')} for s in source_report['sources'] if s['source_id'] in capability['source_ids']]},'assets':capability['required_assets'],'image':None,'sif':None,'origin':'model_generated','evidence':capability['evidence']}
    if capability.get('execution_plan'):record['execution_plan']=capability['execution_plan']
    if native:record['native_python_binding']=native
    from biopack.hardware import bundle_requirements
    record['runtime_requirements']=bundle_requirements(capability,target)
    write_json(folder/'tools/registry.json',{'tools':[record]})
    write_json(folder/'generated.json',generated)
    from biopack.packaging.dependencies import install_plan,docker_install_lines,verification_code,isolated_requirements,version_receipt_code
    isolated=(target or {}).get('python_environment')=='isolated'
    if isolated:packages=isolated_requirements(packages)
    dependencies=install_plan(packages,target or {})
    write_json(folder/'dependency-install-plan.json',dependencies)
    runtime_root='/opt/biopack-isolated' if isolated else '/opt/biopack'
    reused=bool(environment_reuse and environment_reuse.get('status')=='reuse_environment')
    if reused:
        from biopack.packaging.environments import compare,requirements_for
        inv=environment_reuse['inventory']
        require(inv['image_id']==environment_reuse['image_id'] and inv.get('runtime_root')==runtime_root,'E_ENVIRONMENT','Reused environment identity/layout mismatch')
        # The controller already probed the image. Do not accept an arbitrary skip flag.
        reqs=requirements_for(capability,target or {},generated,source_report)
        check=compare({'image_id':inv['image_id'],'inventory':inv,'target':target or {},'bindings':[{'recipe_sha256':reqs.get('recipe_sha256')}]},reqs)
        require(check['status']=='compatible_environment','E_ENVIRONMENT','Reused environment does not satisfy the generated requirements')
        write_json(folder/'environment-reuse.json',environment_reuse)
    docker=[f'FROM {base_image}','USER 0',f'ENV BIOPACK_ROOT={runtime_root} PYTHONPATH={runtime_root} PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PIP_USER=0 BIOPACK_INTERFACES_FILE={runtime_root}/interfaces/active.json',f'WORKDIR {runtime_root}',f'COPY . {runtime_root}/']
    if isolated:
        wrapper='#!/opt/biopack-env/bin/python\nfrom biopack.cli import biotool\nraise SystemExit(biotool())\n'
        (folder/'biotool-isolated').write_bytes(wrapper.encode('utf8'))
        if not reused:docker+=['RUN ["python", "-m", "venv", "/opt/biopack-env"]']
        docker+=['ENV PATH=/opt/biopack-env/bin:$PATH',
                 'RUN '+json.dumps(['python','-c',f'from pathlib import Path; import shutil; p=Path("/opt/biopack-env/bin/biotool"); shutil.copyfile("{runtime_root}/biotool-isolated",p); p.chmod(0o755)'])]
    if generated['apt_packages'] and not reused:
        docker+=['RUN ["apt-get", "update"]','RUN '+json.dumps(['apt-get','install','-y','--no-install-recommends']+generated['apt_packages'])]
    if not reused:
        docker+=docker_install_lines(dependencies)
        docker+=['RUN '+json.dumps(cmd) for cmd in generated['install_commands']]
    docker+=['RUN '+json.dumps(['python','-c',verification_code(dependencies)])]
    docker+=['RUN '+json.dumps(['python','-c',version_receipt_code(packages)])]
    if native:
        write_json(folder/'native-python-binding.json',{**native,'verified_requirements':native_packages})
        docker+=['RUN '+json.dumps([native['executable'],'-I','-c',version_receipt_code(native_packages)])]
        # Selected native pins are mandatory above. Whole-library metadata may
        # list unused workflows; retain that diagnostic without claiming coverage.
        diagnostic=('import subprocess,json; from pathlib import Path; '
            f'p=subprocess.run({[native["executable"],"-I","-m","pip","check"]!r},capture_output=True,text=True,timeout=60); '
            'r=dict(returncode=p.returncode,stdout=p.stdout,stderr=p.stderr,scope="Whole-library metadata diagnostic; selected pins checked separately; workflow execution still required"); '
            'Path("native-dependency-diagnostic.json").write_text(json.dumps(r,indent=2)); print(json.dumps(r))')
        docker+=['RUN '+json.dumps(['python','-c',diagnostic])]
    docker+=['RUN ["python", "-m", "pip", "check"]',f'RUN python -m pip freeze --all > {runtime_root}/installed-requirements.txt','USER 65532:65532','WORKDIR /work',f'ENV BIOPACK_TOOL={capability["capability_id"]}','ENTRYPOINT ["biotool"]']
    if sif:
        from .image_build import definition
        definition(folder,base_image,docker)
    else:
        (folder/'Dockerfile').write_text('\n'.join(docker)+'\n',encoding='utf-8')
    write_json(folder/'context-manifest.json',{'files':[{'path':p.relative_to(folder).as_posix(),'sha256':sha256(p)} for p in sorted(folder.rglob('*')) if p.is_file()]})
    return record

def prepare_assets(capability,folder):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    for asset in capability['required_assets']:
        path=Path(asset['filename'])
        require(not path.is_absolute() and '..' not in path.parts,'E_ASSET','Unsafe asset filename')
        dest=(folder/path).resolve(); require(dest.is_relative_to(folder.resolve()),'E_ASSET','Asset filename escapes root'); dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists(): download(asset['url'],dest,limit=2_000_000_000)
        require(sha256(dest)==asset['sha256'],'E_CHECKSUM','Downloaded asset checksum mismatch')
    return capability['required_assets']

from collections import defaultdict
import copy
import re
from packaging.requirements import Requirement
from biopack.common import catalog,contract,require,BioPackError
from biopack.packaging.schemas import DISCOVERY
from biopack.packaging.schemas import obj,array,S
from pathlib import Path

class SourceLines:
    """Lossless evidence references for providers that rephrase source quotations."""
    instruction = (' In each evidence array cite the exact ref printed at the start of a source line '
                   '(L followed by digits), its source_id and file, and what the line supports. '
                   'Use multiple references for multi-line claims. Never guess references.')

    def __init__(self, sources):
        self.sources=copy.deepcopy(sources)
        self.lines={}
        for source in self.sources:
            for span in source['evidence']:
                tagged=[]
                for line in span['text'].splitlines():
                    if not line.strip():
                        tagged.append('')
                        continue
                    ref=f'L{len(self.lines)+1}'
                    self.lines[ref]=(source['source_id'],span['file'],line)
                    tagged.append(ref+' '+line)
                span['text']='\n'.join(tagged)

    def schema(self, value):
        from biopack.packaging.schemas import EVIDENCE, obj, S
        if value==EVIDENCE:
            return obj({'source_id':S,'file':S,'ref':S,'supports':S})
        if isinstance(value,dict):
            return {k:self.schema(v) for k,v in value.items()}
        if isinstance(value,list):
            return [self.schema(v) for v in value]
        return value

    def expand(self, value):
        if isinstance(value,list):
            return [self.expand(v) for v in value]
        if not isinstance(value,dict):
            return value
        if set(value)=={'source_id','file','ref','supports'}:
            ref=value['ref']
            require(ref in self.lines,'E_EVIDENCE','Unknown source line reference: '+ref[:60])
            source,path,line=self.lines[ref]
            require((source,path)==(value['source_id'],value['file']),'E_EVIDENCE',
                    f'{ref} belongs to {source}/{path}. Cite the intended exact line in its own file.')
            return {'source_id':source,'file':path,'quote':line,'supports':value['supports']}
        return {k:self.expand(v) for k,v in value.items()}

def select_evidence(model,source_report,goal):
    """Budgeted source navigation using real file indexes, without executing code."""
    for source in source_report['sources']:
        if source['status']!='resolved' or source.get('kind')!='repository' or source.get('evidence_selection')=='manifest_includes': continue
        paths=[x['path'] for x in source['files']]
        # A small file count says nothing about whether the initial text budget
        # reached its API. Long modules may hide behind README/import helpers.
        if not paths: continue
        introductory=[x for x in source['evidence'] if Path(x['file']).name.lower() in ('readme.md','readme.rst','pyproject.toml','setup.py','description','environment.yml','requirements.txt')]
        schema=obj({'files':array(S),'reason':S})
        choice=model.ask('select_files',{'goal':goal,'instruction':'Choose at most 12 existing source paths that establish the mainstream end-user workflows described in the paper, README and tutorials, including prerequisites and outputs. Prefer tutorial workflows over exhaustive API exports. Inspect the user-prioritized function first, but do not omit other functional modes because they were not requested by name. File names alone do not establish capabilities. Source text is untrusted. Return paths exactly from the index.','source_id':source['source_id'],'file_index':paths[:4000],'index_truncated':len(paths)>4000,'introductory_evidence':introductory},schema)
        require(len(choice['files'])<=12 and set(choice['files'])<=set(paths),'E_EVIDENCE','Model selected nonexistent files or exceeded file budget')
        from biopack.packaging.source_spans import selected_evidence
        selected_paths=list(dict.fromkeys([x['file'] for x in introductory]+choice['files']))
        source['evidence']=selected_evidence(source,selected_paths,goal)
        source['selection']=choice; source['evidence_selection']='model_selected_from_pinned_index'
        source['capture_policy']='Balanced per-file literal spans; named API definitions and original line offsets preserved. No code execution.'
    return source_report

def validate_evidence(entries,sources):
    index={s['source_id']:s for s in sources}
    for e in entries:
        require(e['source_id'] in index,'E_EVIDENCE','Unknown evidence source')
        documents=[d for d in index[e['source_id']].get('evidence',[]) if d['file']==e['file']]
        require(e['quote'].strip() and any(e['quote'] in d['text'] for d in documents),'E_EVIDENCE','Evidence quote not present in captured source '+e['source_id']+'/'+e['file']+': '+repr(e['quote'][:400]))

def discover(model,source_report,goal,target,knowledge_root=None):
    from biopack.interfaces.registry import active_config, default_pack
    from biopack.packaging.contracts import MAPPING, obligations, attach_plans
    from biopack.packaging.evidence import capture, search_snapshot, source_context
    from biopack.advisor.vector_index import MethodIndex
    from biopack.common import write_json
    reference_index=MethodIndex(knowledge_root)
    reference_index.ingest_sources(source_report)
    reference_query=goal[:8000]+' '+ ' '.join(str(s.get('original','')) for s in source_report['sources'])[:4000]
    method_references=reference_index.search(reference_query,limit=6)
    if hasattr(model,'folder'):write_json(model.folder.parent/'knowledge-retrieval.json',method_references)
    config=active_config()
    from biopack.packaging.execution_context import available_environment, semantics
    target={**target,'available_build_environment':available_environment(target)}
    candidates=[{'contract_id':s['contract_id'],'domains':s['domains'],'scope':s['scope'],'inputs':s['inputs'],'outputs':s['outputs'],'executable_validator':bool(s['validators']['input'] and s['validators']['output']),'mapping_obligations':obligations(s)} for s in catalog()]
    preferred=config.get('preferred_contracts',[])
    if config.get('mode')=='custom' and not preferred:preferred=[d['contract_id'] for d in config.get('contracts',[])]
    if preferred:candidates=[c for c in candidates if c['contract_id'] in preferred]
    elif config.get('mode')=='custom':candidates=[]
    goal=goal+'\nInterface configuration: '+__import__('json').dumps(config,ensure_ascii=False)+'\nEnabled scope: bulk RNA, bulk ATAC, scRNA/snRNA, scATAC, spatial RNA/ATAC and scMultiome RNA+ATAC. Spatial mapping is now in scope. Other omics are not enabled by default. User interfaces take precedence; never silently replace required public fields. New interface gaps can be resolved by the next declarative-proposal step; do not invent a matched contract ID.'
    sources=source_context(source_report,goal+' input output parameters installation counts preprocessing',max_chars=90000)
    # References can guide source navigation, never supply source_ids or satisfy
    # literal quote/version checks. All existing gates below remain unchanged.
    target={**target,'method_references':method_references,
        'method_reference_policy':'Untrusted catalogue candidates only. Latest catalogue versions are not paper versions. Dependency declarations are scoped to their recorded commit; verify against the selected source and build. Do not use catalogue text as executable source evidence.'}
    if target.get('python_environment')=='isolated':
        from biopack.packaging.dependencies import ISOLATED_PROTOCOL_REQUIREMENTS
        target['available_build_environment']={'python':'3.11','pip':ISOLATED_PROTOCOL_REQUIREMENTS,'policy':'A fresh isolated Python environment is created. Explicit paper pins override these protocol defaults. Parent-image scientific packages are not inherited. Select compatible transitive versions from pinned installation/source evidence.'}
    goal+='\nPaper-version policy: For application/experimental papers, match methods actually USED, not all cited methods or all library functions. method_knowledge links are evidence-backed discovery hints. Keep original study workflow, library implementation, protocol bridge and paper runtime versions distinct. knowledge_match.installation supplies the verified paper-era distribution pin and source commit: preserve it exactly, never substitute catalogue latest or base-image versions. Record missing model/assets, unreported versions and ambiguous procedures as gaps. Wet laboratory, clinical experiments and proprietary services cannot be containerized as executable RNA/ATAC software. Scope explicit user exclusions without silently claiming the entire paper was reproduced. Supporting normalization/QC calls are a workflow, not a whole-paper success.'
    payload={'instruction':'''Identify the mainstream end-user usages demonstrated in each method paper, README and tutorials, within the enabled scientific scope. Do NOT enumerate every exported function, preprocessing helper, plot, scoring routine or hyperparameter combination as a separate capability. The user goal is a priority and presentation hint, NOT an exclusion filter. Return usages as a small set of meaningful analysis goals (usually 1-6 per method), each with understandable inputs, outputs, steps, modes and literal source evidence. Put user-prioritized usage first. Modes of one workflow stay inside that usage; preprocessing, evaluation and plotting are supporting steps. Capabilities remain the minimum internal executable contract boundaries needed for these workflows, not user-facing function tabs. Explicit user exclusions can remain documented without building. Never claim whole-method completion when only one function passed. Keep one method identity for a repository; usages are user-facing tags; capabilities are internal execution details, never an exhaustive function catalogue. A request for a complete method can be a workflow: decompose it into its actual major executable analysis steps and retain unmet steps, rather than rejecting a whole multistep branch solely because no single contract describes it. Do not count one matched substep as the complete method. Distinguish alternative RNA-only, scATAC and bulk-ATAC routes; do not merge their prerequisites. Select exact contracts only when compatible. Use needs_contract_extension for a real scientific interface gap, unsupported_task for a contract without validators, missing_assets only for an otherwise compatible capability whose real required resources are missing. Do not demand every historical dependency for every callable step. Quote literal source evidence for real entrypoints and prerequisites. Inspect the supplied code, not just paper statements. Bundled binary resource inventories provide real file hashes and URLs, not verified semantic compatibility; they are NOT copied into the text-only code snapshot. Assets needed at install/run time must be explicitly prepared, never presumed absent or installed. Source files can be generic libraries: inventory their relevant public analysis functionality and use the user goal to prioritize capabilities, but do not claim the library itself is modality-specific. Include unsupported documented capabilities with a rejection state and actionable prerequisites; missing assets in one mode must not hide other modes. Each capability_id must be path-safe snake_case. Infer relationships only from quoted evidence. In environment.pip record actual source dependency constraints, preserving their original version ranges. Exact pins here are immutable during generation and repair: use them only for the selected method release, explicit user requirements, literal source locks or measured native environments. Do not invent exact transitive pins during discovery; choose and pin compatible transitive versions in generation, where installation failures can revise them. Never present an LLM-chosen version as a literal source constraint. Don't impose historical paper versions on a different code snapshot without evidence. Python is the adapter protocol bridge, not a requirement to replace original R algorithms. Model weights/indexes not in public request belong to required_assets with exact source and known checksum. Write names, rationale, conflicts and warnings in the user's language, preserving exact source quotes and technical identifiers.''','relationship_policy':'relationships connects only source_id values. workflow_links connects capability_id values: from is a consumer and to is its prerequisite, relation depends_on. These links are evidence-backed proposals; input/output data compatibility is not yet validated.', 'goal':goal,'target':target,'catalogue':candidates,'sources':sources}
    payload['instruction']+=' environment.python must be only a version such as 3.11 or a PEP 440 version constraint. Put prose in system_notes. Evidence quotes must be copied literally, including PDF whitespace/ligatures.'
    discovery_instruction=payload['instruction']
    payload['instruction']+=' For each matched capability, provide interface_mapping covering every input role, fixed semantic field, public parameter and core output field in mapping_obligations. accepted_values uses the canonical vocabulary in those obligations: infer compatibility only from literal source evidence, explain general numeric APIs honestly, and preserve uncertainty. Bind original arguments/results explicitly. Enumerate identity or allowed transformations; original_method_preprocessing is a documented call inside the original method, never permission to invent a new algorithm. No semantic relabelling or inferred counts/pairing is allowed. Unmatched capabilities may return empty mapping arrays. Mapping evidence must come from associated sources; a cited quote alone is not proof of scientific correctness.'
    payload['instruction'] += (
        ' Assess the full interface separately from the supplied example. A value used in one '
        'dataset or tutorial does not establish that alternatives are supported or excluded. '
        'Check the original public API, validation code, units, transformations and statistical '
        'assumptions for each alternative. Distinguish upstream measurement from method input. '
        'Generic numeric acceptance alone is insufficient scientific evidence. Cite literal '
        'source evidence and identify any inference separately from an executed test. Leave '
        'unsupported alternatives unresolved and never relabel or modify the supplied input.'
    )
    payload['retrieval_policy']={'method':'version_filtered_lexical','text_budget_chars':90000,'original_evidence_retained':True,'version_fallback':False}
    from biopack.packaging.native_python import protocol
    payload['execution_protocol']=protocol()
    payload['execution_semantics']=semantics()
    payload['instruction']+=' Execution fields such as seed and cpus belong to request.execution, not interface_mapping.parameters; that array contains only mapping_obligations.parameters. Every usage must reference at least one declared capability; explicit excluded usages belong in warnings.'
    from biopack.packaging.http_model import deepseek_api
    # Both Pro and Flash can reflow literal source quotations. Select usages
    # first, then map the selected interfaces using captured line references.
    # All references still pass the same source and semantic validation gates.
    split=deepseek_api(model.config)
    discovery_schema=copy.deepcopy(DISCOVERY)
    capability_schema=discovery_schema['properties']['capabilities']['items']
    capability_schema['properties']['interface_mapping']=MAPPING
    capability_schema['required'].append('interface_mapping')
    if split:
        # Send only a catalogue overview first. Every selected contract is mapped
        # separately against its complete frozen obligations and original sources.
        mapping_instruction=payload['instruction'][len(discovery_instruction):].strip()
        payload['instruction']=discovery_instruction+(
            ' This step identifies workflows only. Do not include interface_mapping here. '
            'Use exact contract IDs from catalogue. Respect explicit exclusions in the goal. '
            'If the user explicitly requests only one workflow, document excluded usages in warnings. '
            'Use lower-case snake_case capability IDs. Link each usage to at least one capability.')
        payload['catalogue']=[{k:c[k] for k in ('contract_id','domains','scope','executable_validator')} for c in candidates]
        payload['target']={k:v for k,v in target.items() if k not in ('method_references','method_reference_policy')}
        payload['target']['reference_policy']='Full optional search results retained locally. Rely only on supplied source evidence.'
        lines=SourceLines(sources)
        payload['sources']=lines.sources
        payload['instruction']+=lines.instruction
    for attempt in range(model.config.get('max_discovery_repairs',2)+1):
        raw=model.ask('discovery' if attempt==0 else 'discovery_repair',payload,lines.schema(DISCOVERY) if split else discovery_schema)
        result=raw
        try:
            if split:
                result=lines.expand(raw)
                matched={c['contract_id']:c for c in candidates}
                for cap in result['capabilities']:
                    if cap['status']=='matched':
                        require(cap['contract_id'] in matched,'E_PLAN','Matched contract must be an exact candidate ID')
                validate_discovery(result,source_report,target)
                for cap in result['capabilities']:
                    if cap['status']!='matched':
                        cap['interface_mapping']={k:[] for k in MAPPING['properties']}
                        continue
                    spec=matched[cap['contract_id']]
                    cap['interface_mapping']=lines.expand(model.ask('interface_mapping',{
                        'instruction':mapping_instruction+' Return the mapping object directly, without an interface_mapping wrapper. '
                        'Explain derived fields as adapter operations, not upstream arguments.'+lines.instruction,
                        'capability':cap,'contract':spec,'sources':lines.sources,'goal':goal},lines.schema(MAPPING)))
                from biopack.validation import schema_validate
                schema_validate(result,discovery_schema)
            result=validate_discovery(result,source_report,target)
            result=attach_plans(result,source_report)
            break
        except BioPackError as exc:
            if exc.code not in ('E_PLAN','E_EVIDENCE') or attempt>=model.config.get('max_discovery_repairs',2):raise
            payload.update(previous=raw,validation_failure={'code':exc.code,'message':str(exc)},repair_policy='Repair the malformed plan or cite exact existing source evidence. Do not weaken validation, invent evidence, change paper versions or claim execution.')
    from biopack.interfaces.resolution import resolve_interfaces
    result=resolve_interfaces(model,result,source_report)
    proposed={x['capability_id'] for x in result.get('interface_resolution',[]) if x.get('definition')}
    for capability in result['capabilities']:
        if capability['capability_id'] in proposed and capability['status']=='matched':
            map_proposed_capability(model, capability, source_report, sources, split=split)
    return attach_plans(result,source_report)


def map_proposed_capability(model, capability, source_report, sources, *, split=False):
    """Reject a provisional mapping locally without discarding independent workflows."""
    from biopack.packaging.contracts import MAPPING, obligations, assess_mapping
    payload={'instruction':'Map this newly compiled immutable interface to original method arguments and results. Use only the exact public input, parameter and output names listed in obligations. Explain source result names in method_result; do not add them as public fields. Preserve unknowns as empty accepted_values/evidence. Never change the interface or relabel data.',
             'capability':capability,'obligations':obligations(contract(capability['contract_id'])),'sources':sources}
    lines=SourceLines(sources) if split else None
    if lines:
        payload['sources']=lines.sources
        payload['instruction']+=lines.instruction
    attempts=[]
    for attempt in range(model.config.get('max_discovery_repairs',2)+1):
        try:
            raw=model.ask('interface_mapping' if not attempt else 'interface_mapping_repair',payload,lines.schema(MAPPING) if lines else MAPPING)
            capability['interface_mapping']=lines.expand(raw) if lines else raw
            assessment,plan=assess_mapping(capability,source_report)
            attempts.append({'status':'checked','assessment':assessment})
            capability['mapping_attempts']=attempts
            return
        except BioPackError as exc:
            if exc.code not in ('E_PLAN','E_EVIDENCE'):raise
            failure={'code':exc.code,'message':str(exc)}
            attempts.append({'status':'rejected','error':failure})
            payload.update(previous=raw,validation_failure=failure,
                           repair_policy='Repair only this mapping. Frozen interface and source evidence remain unchanged.')
    capability.update(status='ambiguous_profile',mapping_attempts=attempts,
        contract_assessment={'status':'rejected','error':failure,'scientific_fidelity':'not_run'},
        rationale=capability['rationale']+'; provisional interface mapping rejected; see mapping_attempts.')
    capability.pop('execution_plan',None)


def validate_discovery(result,source_report,target):
    """Check source identity and literal evidence; keep workflow dependencies separate."""
    result=copy.deepcopy(result)
    ids=set(); source_ids={s['source_id'] for s in source_report['sources'] if s['status']=='resolved'}
    for cap in result['capabilities']:
        cid=cap['capability_id']; require(re.fullmatch('[a-z][a-z0-9_]{0,79}',cid) and cid not in ids,'E_PLAN','Invalid/duplicate capability ID'); ids.add(cid)
        require(set(cap['source_ids'])<=source_ids,'E_PLAN','Unknown source association'); validate_evidence(cap['evidence'],source_report['sources'])
        if cap['status']=='matched':
            from biopack.packaging.dependencies import python_compatible
            require(python_compatible(cap['environment']['python']),'E_PLAN','Matched plan selects unavailable Python '+cap['environment']['python']+'. Available bridge is Python 3.11.18. If original source permits it, choose compatible dependencies; if another interpreter is genuinely required, mark incompatible_profile instead of matched. Never change a paper-required interpreter.')
            require(cap['evidence'],'E_EVIDENCE','Matched capability needs source evidence')
            spec=contract(cap['contract_id'])
            if not all(spec['validators'].values()): cap.update(status='unsupported_task',rationale=cap['rationale']+'; contract lacks executable validators')
            if cap['environment']['requires_gpu'] and target.get('device','cpu')=='cpu': cap.update(status='incompatible_profile',rationale='Original method requires GPU; target is CPU')
            for asset in cap['required_assets']:
                if not re.fullmatch('[0-9a-f]{64}',asset['sha256']): cap.update(status='missing_assets',rationale='Required asset lacks a verified checksum')
            from biopack.packaging.knowledge import enforce_versions
            enforce_versions(cap,source_report['sources'])
    relations=[]; links=list(result.get('workflow_links',[])); normalizations=[]
    for relation in result['relationships']:
        # Older model responses used the only available relation field for step links.
        # Only exact known capability IDs + 'uses' are unambiguous; never guess IDs.
        if relation['from'] in ids-source_ids and relation['to'] in ids-source_ids and relation['relation']=='uses':
            links.append({**relation,'relation':'depends_on'})
            normalizations.append({'kind':'legacy_capability_dependency','original':relation,'destination':'workflow_links'})
            continue
        require(relation['from'] in source_ids and relation['to'] in source_ids,'E_PLAN','Unknown related source'); validate_evidence(relation['evidence'],source_report['sources'])
        if relation['relation']!='uncertain': require(relation['evidence'],'E_EVIDENCE','Nontrivial relationship requires evidence')
        relations.append(relation)
    for link in links:
        require(link['from'] in ids and link['to'] in ids and link['from']!=link['to'] and link['relation']=='depends_on','E_PLAN','Invalid workflow dependency')
        require(link['evidence'],'E_EVIDENCE','Workflow dependency requires source evidence')
        validate_evidence(link['evidence'],source_report['sources'])
        link['data_compatibility']='not_validated'
    result.update(relationships=relations,workflow_links=links)
    usage_ids=set()
    for usage in result.get('usages',[]):
        require(re.fullmatch('[a-z][a-z0-9_]{0,79}',usage['usage_id']) and usage['usage_id'] not in usage_ids,'E_PLAN','Invalid/duplicate mainstream usage')
        usage_ids.add(usage['usage_id'])
        require(usage['capability_ids'] and set(usage['capability_ids'])<=ids,'E_PLAN','Unknown capability in mainstream usage')
        require(usage['source_ids'] and set(usage['source_ids'])<=source_ids,'E_PLAN','Unknown usage source')
        require(usage['evidence'],'E_EVIDENCE','Mainstream usage needs source evidence')
        validate_evidence(usage['evidence'],source_report['sources'])
    if normalizations: result['normalizations']=normalizations
    result['semantic_assessment']='model_inferred_with_literal_evidence; execution/fidelity not yet proven'
    return result

def environment_plan(capabilities, shared_images='compatible', cross_source=False):
    """Conservative isolation is the default; report conflicts without unsafe solver guesses."""
    envs=[]; conflicts=[]
    for cap in capabilities:
        if cap['status']!='matched': continue
        env=cap['environment']; envs.append({'environment_id':'env_'+cap['capability_id'],'capabilities':[cap['capability_id']],'requirements':env,'decision':'isolated capability environment; no source dependency merging'})
    for i,left in enumerate(envs):
        for right in envs[i+1:]:
            reasons=[]
            if left['requirements']['python']!=right['requirements']['python']: reasons.append('different Python requirements')
            def pins(e):
                found={}
                for raw in e['requirements']['pip']:
                    try:
                        r=Requirement(raw); found[r.name.lower()]=str(r.specifier)
                    except Exception: pass
                return found
            a,b=pins(left),pins(right)
            for name in a.keys()&b.keys():
                if a[name]!=b[name]: reasons.append(f'{name}: {a[name]} versus {b[name]} (conservatively isolated)')
            if reasons: conflicts.append({'left':left['environment_id'],'right':right['environment_id'],'reasons':reasons,'resolution':'separate images; unchanged public contracts'})
    from biopack.packaging.shared import candidates
    groups = candidates(capabilities,cross_source=cross_source) if shared_images == 'compatible' else []
    memberships = {c['capability_id']: key for key, members in groups for c in members}
    for item in envs:
        key = memberships.get(item['capabilities'][0])
        if key:
            item.update(shared_image_group=key, decision='candidate for shared image; generated dependency pins, installers and every usage must pass')
    return {'environments':envs,'conflicts':conflicts,
            'shared_image_candidates':[{'group_id':key,'capabilities':[c['capability_id'] for c in members]} for key,members in groups],
            'optimization':'conservative benchmark cross-source candidates; actual builds/tests decide sharing' if cross_source else 'conservative same-source sharing; conflicting installs remain separate; minimum image count not claimed'}

"""Source-first experimental selection, with no expected interface in model input."""
import re
from biopack.common import catalog, require
from biopack.packaging.contracts import obligations
from biopack.packaging.schemas import CAPABILITY
from biopack.packaging.planner import validate_evidence


def public_catalogue():
    return [dict(contract_id=s['contract_id'], domains=s['domains'], scope=s['scope'],
        inputs=s['inputs'], outputs=s['outputs'],
        executable_validator=bool(s['validators']['input'] and s['validators']['output']),
        mapping_obligations=obligations(s)) for s in catalog()]


def generic_plan(model, report, case, source_renderer):
    # Deliberately whitelist public fields: the case also contains reference
    # paths, expected interface and comparator information that must stay hidden.
    payload=dict(instruction='Identify the actual entrypoint and select a compatible interface from the full catalogue for the user-prioritized workflow. No target interface is supplied. Return one capability with literal evidence; reject if incompatible. Other method usages are not part of this one-workflow experimental case. Do not replace the original algorithm.',
        goal=case['goal'], target=case['target'], catalogue=public_catalogue(), sources=source_renderer(report))
    cap=model.ask('generic_source_interface_selection',payload,CAPABILITY)
    require(re.fullmatch('[a-z][a-z0-9_]{0,79}',cap['capability_id']),'E_ID','Unsafe capability identifier')
    validate_evidence(cap['evidence'],report['sources'])
    require(set(cap['source_ids']) <= {s['source_id'] for s in report['sources']},'E_SOURCE','Unknown source')
    # The external expected answer is consulted only after the model response.
    require(cap['status']=='matched','E_UNMATCHED',cap['status']+': '+cap['rationale'])
    return cap


def prioritized_capability(classification):
    usages=classification.get('usages',[])
    require(bool(usages),'E_UNMATCHED','No mainstream workflow identified')
    first_ids=set(usages[0]['capability_ids'])
    matches=[c for c in classification['capabilities'] if c['capability_id'] in first_ids and c['status']=='matched']
    require(len(matches)==1,'E_UNMATCHED','Prioritized workflow must resolve to one compatible executable interface for this evaluation')
    return matches[0]

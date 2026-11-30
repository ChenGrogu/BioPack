"""Public execution semantics and measured base metadata, never controller secrets."""
import copy
import json
from biopack import process
from biopack.common import require


def semantics():
    return {
        'version': '1.0.0',
        'resource_caps': ['execution.cpus', 'execution.memory_mb', 'execution.timeout_seconds'],
        'algorithm_settings': 'Algorithm/BLAS worker count belongs to the documented original-method settings, within the resource cap. A one-worker method remains valid with execution.cpus=4. Never demand cap equality to worker count or rewrite the public request.',
        'seed': 'execution.seed controls stochastic algorithms; preserve its meaning.',
        'representation': 'Preserve source numeric storage when crossing language boundaries; raw-count semantics alone do not imply integer and double yield identical numerical fits. Record dtype conversions; never round estimated counts.',
        'evidence': 'Requested limits, algorithm settings, enforced runtime limits and measured usage are distinct provenance fields.',
    }


def measured_base(image):
    from biopack.packaging.environments import probe
    info=json.loads(process.check_output(['docker','image','inspect',image],text=True,timeout=30))[0]
    inventory=probe(info['Id'])
    require(inventory['status']=='passed','E_ENVIRONMENT_PROBE','Base inventory unavailable')
    return {k:copy.deepcopy(inventory[k]) for k in
            ('image_id','python','python_executable','python_packages','r_packages','platform','coverage','scope')}


def available_environment(target):
    inventory=target.get('packaging_context',{}).get('base_environment')
    policy='Use exact source-backed direct pins. Measured installed metadata is not proof of API compatibility. Never substitute a base version for a paper-required version.'
    if not inventory:
        return {'status':'not_measured','python':None,'pip':[], 'policy':policy+' No installed versions are asserted for classification-only requests.'}
    return {'status':'measured','image_id':inventory['image_id'],'python':inventory['python'],
            'pip':[name+'=='+version for name,version in sorted(inventory['python_packages'].items())], 'policy':policy}

"""Evidence required to revisit a failed installation with a different base."""
import re
from pathlib import Path
from .oci import read_json,digest


def changed_base(root,software_id,base,variant='default'):
    # Mutable aliases cannot establish that the measured environment changed.
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',base):return None
    if not re.fullmatch(r'[a-f0-9]{20}',software_id):raise ValueError('Invalid software identity')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,48}',variant):raise ValueError('Invalid image variant')
    identity=software_id if variant=='default' else software_id+'--'+variant
    prior=sorted((Path(root)/'installations'/identity).glob('*/attempt.json'))
    if not prior:return None
    last=read_json(prior[-1]);old=last.get('base_image_id','')
    if last.get('status')!='failed' or not re.fullmatch(r'sha256:[a-f0-9]{64}',old) or old==base:return None
    return {'reason':'A different measured base was selected from the declared dependency constraints',
        'previous_attempt':str(prior[-1]),'previous_attempt_sha256':digest(prior[-1]),
        'previous_base_image_id':old,'selected_base_image_id':base,
        'scope':'New development attempt; prior failure retained; no scientific validator changes'}

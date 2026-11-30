"""Container-only, bounded observer of three original MultiVI training updates."""
import hashlib
import json
import os
from pathlib import Path
import pickle
import runpy
import sys

mode, request_file, destination = sys.argv[1:]
destination = Path(destination)
records = []
completed_steps = 0


class Captured(BaseException):
    pass


def capture(frame, event, arg):
    global completed_steps
    if (event not in ('call', 'return') or frame.f_code.co_name != 'training_step'
            or frame.f_globals.get('__name__') != 'scvi.train._trainingplans'):
        return
    plan = frame.f_locals.get('self')
    if type(plan).__name__ != 'AdversarialTrainingPlan':
        return
    import numpy as np
    import random
    import torch

    def digest(value):
        return hashlib.sha256(value).hexdigest()

    def array(value):
        strides = list(value.stride()) if torch.is_tensor(value) else None
        if torch.is_tensor(value):
            value = value.detach().cpu().numpy()
        value = np.asarray(value)
        if value.dtype.hasobject:
            raise TypeError('Object dtype cannot be compared by bytes')
        return dict(shape=list(value.shape), dtype=str(value.dtype), strides=strides,
                    sha256=digest(value.tobytes(order='C')))

    def tensors(value):
        if isinstance(value, dict):
            return {str(k): tensors(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [tensors(v) for v in value]
        if torch.is_tensor(value) or isinstance(value, np.ndarray):
            return array(value)
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        raise TypeError('Unrecognized batch value: ' + type(value).__name__)

    trainer = plan.trainer
    if event == 'return':
        completed_steps += 1
    row = dict(event=event, current_epoch=int(trainer.current_epoch),
        batch_idx=int(frame.f_locals['batch_idx']), global_step=int(trainer.global_step),
        completed_training_steps=completed_steps, batch=tensors(frame.f_locals['batch']),
        plan_state={key: array(value) for key, value in plan.state_dict().items()},
        rng=dict(torch=array(torch.get_rng_state()),
                 numpy=digest(pickle.dumps(np.random.get_state(), protocol=4)),
                 python=digest(pickle.dumps(random.getstate(), protocol=4))),
        loss=None if event == 'call' else float(arg.detach().cpu()),
        threads=torch.get_num_threads(), interop_threads=torch.get_num_interop_threads(),
        deterministic_algorithms=torch.are_deterministic_algorithms_enabled())
    if not records:
        if row['global_step'] != 0 or row['batch_idx'] != 0:
            raise RuntimeError('Initial step missed')
        row['split_indices'] = {key: array(getattr(trainer.datamodule, key))
                               for key in ('train_idx', 'val_idx', 'test_idx')}
    records.append(row)
    (destination / 'trace.json').write_text(json.dumps(dict(mode=mode,
        status='captured_three_steps_not_analysis' if completed_steps == 3 else 'capturing',
        records=records, completed_training_steps=completed_steps,
        completed_scientific_fits=0, analysis_acceptance=False,
        environment={key: os.environ.get(key) for key in ('PYTHONHASHSEED', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS')},
        caveat='Original full inputs and original algorithms; intentionally stopped after three training steps. '
               'Observation overhead exists. This is not a completed analysis or fidelity pass.'),
        indent=2, allow_nan=False), encoding='utf8')
    if completed_steps == 3:
        sys.setprofile(None)
        raise Captured()


sys.setprofile(capture)
try:
    if mode == 'reference':
        sys.argv = ['/code/multivi_original_full.py', request_file, str(destination)]
        runpy.run_path('/code/multivi_original_full.py', run_name='__main__')
    elif mode == 'biotool':
        sys.argv = ['biotool', 'run', '--request', request_file, '--output', str(destination)]
        runpy.run_path('/usr/local/bin/biotool', run_name='__main__')
    else:
        raise ValueError('Unknown mode')
except Captured:
    pass
finally:
    sys.setprofile(None)
if completed_steps != 3:
    raise RuntimeError('Three-step capture incomplete')
print('Captured three original training steps; not a completed scientific analysis', flush=True)

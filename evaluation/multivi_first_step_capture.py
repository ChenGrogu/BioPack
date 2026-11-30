"""Container-only observer: stop before the first optimizer update on full inputs."""
import hashlib
import json
import os
from pathlib import Path
import pickle
import runpy
import sys

mode, request_file, destination = sys.argv[1:]
destination = Path(destination)


class Captured(BaseException):
    pass


def digest(value):
    return hashlib.sha256(value).hexdigest()


def capture(frame, event, arg):
    if (event != 'call' or frame.f_code.co_name != 'training_step'
            or frame.f_globals.get('__name__') != 'scvi.train._trainingplans'):
        return
    plan = frame.f_locals.get('self')
    if type(plan).__name__ != 'AdversarialTrainingPlan':
        return
    sys.setprofile(None)
    import numpy as np
    import random
    import torch

    def array(value):
        if torch.is_tensor(value):
            value = value.detach().cpu().numpy()
        value = np.asarray(value)
        if value.dtype.hasobject:
            raise TypeError('Object arrays cannot supply a deterministic byte hash')
        return dict(shape=list(value.shape), dtype=str(value.dtype), sha256=digest(value.tobytes(order='C')))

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
    if trainer.global_step != 0 or frame.f_locals['batch_idx'] != 0:
        raise RuntimeError('First-step observation was missed; refuse partial-train interpretation')
    dm = trainer.datamodule
    record = dict(status='captured_before_first_training_update_not_analysis', mode=mode,
        observation_point='AdversarialTrainingPlan.training_step entry, global_step=0, batch_idx=0',
        global_step=int(trainer.global_step), batch_idx=int(frame.f_locals['batch_idx']),
        current_epoch=int(trainer.current_epoch),
        batch=tensors(frame.f_locals['batch']),
        split_indices={name: array(getattr(dm, name)) for name in ('train_idx', 'val_idx', 'test_idx')},
        plan_state={key: array(value) for key, value in plan.state_dict().items()},
        rng=dict(torch=array(torch.get_rng_state()),
            numpy=digest(pickle.dumps(np.random.get_state(), protocol=4)),
            python=digest(pickle.dumps(random.getstate(), protocol=4))),
        threads=torch.get_num_threads(), interop_threads=torch.get_num_interop_threads(),
        deterministic_algorithms=torch.are_deterministic_algorithms_enabled(),
        float32_matmul_precision=torch.get_float32_matmul_precision(),
        environment={key: os.environ.get(key) for key in ('PYTHONHASHSEED', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS')},
        completed_scientific_fits=0, optimizer_updates=0, analysis_acceptance=False,
        caveat='Original training setup and sanity validation may run before observation. '
               'This intentional diagnostic stop is not a completed analysis or fidelity pass.')
    (destination / 'first-step.json').write_text(json.dumps(record, indent=2, allow_nan=False), encoding='utf8')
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
        raise ValueError('Unknown diagnostic mode')
except Captured:
    pass
finally:
    sys.setprofile(None)
if not (destination / 'first-step.json').is_file():
    raise RuntimeError('No first-step capture produced')
print('Captured original entrypoint state before first training update', flush=True)

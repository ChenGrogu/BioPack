"""Container-only observation of original MultiVI training and validation.

No loss, optimizer, data, seed, stopping criterion or model is changed. A
prospectively fixed epoch boundary ends this diagnostic, not an accepted fit.
"""
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import pickle
import random
import runpy
import sys
import time

import numpy as np
import torch
from scvi.train._trainingplans import AdversarialTrainingPlan as Plan

mode, request_file, output_dir, epoch_limit = sys.argv[1:]
out = Path(output_dir)
limit = int(epoch_limit)
assert 1 <= limit <= 20
started = time.monotonic()
stream = None  # biotool must see an empty output directory at startup.
steps = 0
events = 0
captured = False
phase = None


class Captured(BaseException):
    pass


def digest(value):
    return hashlib.sha256(value).hexdigest()


def array(value):
    strides = list(value.stride()) if torch.is_tensor(value) else None
    if torch.is_tensor(value):
        value = value.detach().cpu().numpy()
    value = np.asarray(value)
    if value.dtype.hasobject:
        raise TypeError('Object arrays cannot be compared as raw bytes')
    return dict(shape=list(value.shape), dtype=str(value.dtype), strides=strides,
                sha256=digest(value.tobytes(order='C')))


def tensors(value):
    if torch.is_tensor(value) or isinstance(value, np.ndarray):
        return array(value)
    if isinstance(value, dict):
        return {str(k): tensors(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [tensors(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError('Unrecognized tensor structure: ' + type(value).__name__)


def scalars(value):
    if torch.is_tensor(value):
        return scalars(value.detach().cpu().tolist())
    if isinstance(value, dict):
        return {str(k): scalars(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [scalars(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return {'nonfinite': str(value)}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return {'type': type(value).__name__}


def emit(plan, event, **kwargs):
    global events, stream
    if stream is None:
        stream = (out / 'events.jsonl').open('w', buffering=1)
    trainer = plan.trainer
    row = dict(event=event, epoch=int(trainer.current_epoch),
               step=int(trainer.global_step), sanity_checking=trainer.sanity_checking,
               elapsed_seconds=time.monotonic() - started, **kwargs)
    stream.write(json.dumps(row, allow_nan=False) + '\n')
    events += 1


def rng():
    return dict(torch=array(torch.get_rng_state()),
                numpy=digest(pickle.dumps(np.random.get_state(), protocol=4)),
                python=digest(pickle.dumps(random.getstate(), protocol=4)))


def snapshot(plan):
    return dict(plan_state=tensors(plan.state_dict()),
                optimizers=[tensors(opt.state_dict()) for opt in plan.trainer.optimizers],
                callbacks=[dict(type=type(cb).__name__, state=scalars(cb.state_dict()))
                           for cb in plan.trainer.callbacks],
                metrics=scalars(plan.trainer.callback_metrics), rng=rng())


originals = {name: getattr(Plan, name) for name in
             ('training_step', 'validation_step', 'on_validation_epoch_end',
              'on_train_epoch_end', 'log')}


@functools.wraps(originals['log'])
def observed_log(self, name, value, *args, **kwargs):
    result = originals['log'](self, name, value, *args, **kwargs)
    if name in ('train_loss', 'validation_loss'):
        emit(self, 'loss', phase=phase, name=name, value=float(value.detach().cpu()))
    return result


def observed_step(name):
    @functools.wraps(originals[name])
    def wrapper(self, batch, batch_idx):
        global steps, captured, phase
        phase = name
        if name == 'training_step' and batch_idx == 0:
            emit(self, 'epoch_start', snapshot=snapshot(self),
                 split_indices={key: array(getattr(self.trainer.datamodule, key))
                                for key in ('train_idx', 'val_idx', 'test_idx')})
            if self.current_epoch >= limit:
                captured = True
                raise Captured()
        emit(self, 'step_enter', phase=name, batch_idx=int(batch_idx),
             batch=tensors(batch), rng=rng())
        value = originals[name](self, batch, batch_idx)
        if name == 'training_step':
            steps += 1
        emit(self, 'step_return', phase=name, batch_idx=int(batch_idx), rng=rng(),
             value=None if value is None else float(value.detach().cpu()))
        return value
    return wrapper


def observed_end(name):
    @functools.wraps(originals[name])
    def wrapper(self):
        result = originals[name](self)
        emit(self, name, snapshot=snapshot(self))
        return result
    return wrapper


Plan.log = observed_log
for name in ('training_step', 'validation_step'):
    setattr(Plan, name, observed_step(name))
for name in ('on_train_epoch_end', 'on_validation_epoch_end'):
    setattr(Plan, name, observed_end(name))
try:
    if mode == 'reference':
        sys.argv = ['/code/multivi_original_full.py', request_file, str(out)]
        runpy.run_path('/code/multivi_original_full.py', run_name='__main__')
    elif mode == 'biotool':
        sys.argv = ['biotool', 'run', '--request', request_file, '--output', str(out)]
        runpy.run_path('/usr/local/bin/biotool', run_name='__main__')
    else:
        raise ValueError('Unknown entrypoint mode')
except Captured:
    pass
finally:
    for name, value in originals.items():
        setattr(Plan, name, value)
    if stream is not None:
        stream.close()
    (out / 'trace.json').write_text(json.dumps(dict(mode=mode,
        status='captured_epochs_not_analysis' if captured else 'incomplete_diagnostic',
        epoch_limit=limit, training_steps=steps, events=events,
        events_sha256=digest((out / 'events.jsonl').read_bytes()) if stream is not None else None,
        environment={key: os.environ.get(key) for key in
                     ('PYTHONHASHSEED', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS')},
        completed_scientific_fits=0, analysis_acceptance=False,
        observation='Stage wrappers and tensor hashes add overhead; original functions/inputs/parameters preserved.'),
        indent=2), encoding='utf8')
if not captured:
    raise RuntimeError('Did not reach the prospective epoch boundary')
print('Captured original training/validation epochs; not a completed analysis', flush=True)

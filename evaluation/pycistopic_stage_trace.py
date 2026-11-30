"""Low-overhead container observer: wrap stage boundaries, not every Python call."""
import runpy
import sys
import ray
import pycisTopic.lda_models as models
original = models.run_cgs_model._function


def resources():
    """Actual cgroup-v2 counters when exposed; no inferred memory measurements."""
    from pathlib import Path
    result = {}
    for key, filename in [('memory_current_bytes', 'memory.current'),
                          ('memory_peak_bytes', 'memory.peak'), ('memory_limit_bytes', 'memory.max')]:
        try:
            raw = (Path('/sys/fs/cgroup') / filename).read_text().strip()
            result[key] = int(raw) if raw.isdecimal() else raw
        except (OSError, ValueError):
            result[key] = None
    try:
        result['cpu_stat'] = dict((key, int(value)) for key, value in
                                 (line.split() for line in Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines()))
    except (OSError, ValueError):
        result['cpu_stat'] = None
    return result


def observed(*args, **kwargs):
    import faulthandler
    import json
    import os
    from pathlib import Path
    import time
    import lda
    root = Path('/outputs'); tick = time.monotonic()
    stream = (root / ('worker-' + str(os.getpid()) + '.jsonl')).open('w', buffering=1)
    stacks = (root / ('stack-' + str(os.getpid()) + '.log')).open('w', buffering=1)
    faulthandler.dump_traceback_later(120, repeat=True, file=stacks)

    def emit(event, function, **extra):
        stream.write(json.dumps(dict(event=event, function=function, elapsed_seconds=time.monotonic() - tick,
                                    cgroup_v2=resources(), **extra)) + '\n')

    def timed(function):
        count = 0
        def wrapper(*a, **k):
            nonlocal count
            number = count; count += 1
            emit('call', function.__name__, invocation=number)
            value = function(*a, **k)
            emit('return', function.__name__, invocation=number)
            return value
        return wrapper

    originals = {name: getattr(lda.LDA, name) for name in ('_initialize', '_sample_topics')}
    for name, function in originals.items(): setattr(lda.LDA, name, timed(function))
    emit('worker_started', 'run_cgs_model', matrix_shape=list(args[0].shape), nnz=int(args[0].nnz),
         n_iter=kwargs['n_iter'], n_topics=kwargs['n_topics'], profiler_enabled=False)
    try:
        value = original(*args, **kwargs)
        emit('worker_finished', 'run_cgs_model')
        return value
    finally:
        for name, function in originals.items(): setattr(lda.LDA, name, function)
        faulthandler.cancel_dump_traceback_later(); stream.close(); stacks.close()


models.run_cgs_model = ray.remote(observed)
sys.argv = ['/code/pycistopic_original.py', sys.argv[1], sys.argv[2]]
runpy.run_path('/code/pycistopic_original.py', run_name='__main__')
import json
from pathlib import Path
(Path('/outputs') / 'observer-resources.json').write_text(json.dumps(dict(cgroup_v2=resources(),
    scope='Container-wide cgroup-v2 counters after the original script returned; null means unavailable'), indent=2))

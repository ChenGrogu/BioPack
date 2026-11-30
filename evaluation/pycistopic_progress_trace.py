"""Container-only observer around the unchanged native Ray CGS implementation.

Original source, inputs and iteration count remain unchanged. Trace timing is
diagnostic and includes profiling overhead. The host limits this probe to 600 s.
"""
import runpy
import sys
import ray
import pycisTopic.lda_models as models

original = models.run_cgs_model._function


def observed(*args, **kwargs):
    import json
    import os
    from pathlib import Path
    import sys
    import time
    import faulthandler

    destination = Path('/outputs')
    stream = (destination / ('worker-' + str(os.getpid()) + '.jsonl')).open('w', buffering=1)
    stacks = (destination / ('stack-' + str(os.getpid()) + '.log')).open('w', buffering=1)
    faulthandler.dump_traceback_later(120, repeat=True, file=stacks)
    started = time.monotonic()

    def emit(value):
        stream.write(json.dumps(dict(elapsed_seconds=time.monotonic() - started, **value)) + '\n')

    matrix = args[0]
    emit(dict(event='worker_started', matrix_shape=list(matrix.shape), nnz=int(matrix.nnz),
              n_iter=kwargs['n_iter'], n_topics=kwargs['n_topics'], scientific_algorithm_modified=False))

    def profile(frame, event, value):
        module = frame.f_globals.get('__name__', '')
        name = frame.f_code.co_name
        if event not in ('call', 'return'):
            return
        if module == 'lda.lda' and name in ('fit', '_fit', '_initialize', '_sample_topics'):
            row = dict(event=event, module=module, function=name)
            parent = frame.f_back
            if parent is not None:
                for key in ('it', 'iteration', 'i'):
                    if isinstance(parent.f_locals.get(key), int):
                        row['iteration'] = parent.f_locals[key]
                        break
            emit(row)
        elif module.startswith('tmtoolkit.topicmod.evaluate') and name.startswith('metric_'):
            emit(dict(event=event, module=module, function=name))

    sys.setprofile(profile)
    try:
        return original(*args, **kwargs)
    finally:
        sys.setprofile(None)
        faulthandler.cancel_dump_traceback_later()
        emit(dict(event='worker_finished'))
        stream.close()
        stacks.close()


models.run_cgs_model = ray.remote(observed)
sys.argv = ['/code/pycistopic_original.py', sys.argv[1], sys.argv[2]]
runpy.run_path('/code/pycistopic_original.py', run_name='__main__')

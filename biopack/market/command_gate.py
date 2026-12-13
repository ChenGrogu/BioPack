"""Opt-in host-side admission for disk-heavy runtime commands."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import time
from biopack import process


def image_operation(argv):
    if not argv or argv[0]!='docker':return False
    if len(argv)>1 and argv[1] in ('build','load','pull','import','save'):return True
    return len(argv)>2 and ((argv[1]=='image' and argv[2] in ('build','load','pull','import','save')) or
                           (argv[1]=='buildx' and argv[2]=='build'))


@contextmanager
def file_slot(path, check=None):
    path=Path(path)
    if not path.is_absolute() or path.is_symlink():raise ValueError('Host runtime gate requires an absolute regular-file path')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        if handle.tell()==0:handle.write(b'\0');handle.flush()
        acquired=False
        try:
            while not acquired:
                if check is not None:check()
                handle.seek(0)
                try:
                    if os.name=='nt':
                        import msvcrt
                        msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                    else:
                        import fcntl
                        fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                    acquired=True
                except OSError as exc:
                    if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):raise
                    time.sleep(.25)
            if check is not None:check()
            yield
        finally:
            if acquired:
                handle.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(),fcntl.LOCK_UN)


@contextmanager
def claim(argv,event):
    operation=image_operation(argv)
    config=process.settings().get('market_command_gate') if operation else None
    if config is None:
        if operation:
            from .runtime_guard import ensure_available
            ensure_available()
        yield
        return
    if not isinstance(config,dict) or set(config)!={'path'}:raise ValueError('Invalid market_command_gate configuration')
    from .runtime_guard import require_open,ensure_available
    requested=time.time();event({'host_slot_requested':requested,'host_slot_path':config['path']})
    with file_slot(config['path'],check=require_open):
        acquired=time.time();event({'host_slot_acquired':acquired,'host_queue_seconds':acquired-requested})
        ensure_available()
        yield

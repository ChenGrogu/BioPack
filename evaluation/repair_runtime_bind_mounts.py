"""One-off Linux administrator repair of explicitly owned dead data mounts.

Not part of the analysis runtime or release. Used only after a project drvfs
connection failed, preserving the container process, image, data and flags.
Every invocation needs an inspected full container ID and exact mount list.
"""
import ctypes
import json
import os
from pathlib import Path
import sys


def main(path):
    spec=json.loads(Path(path).read_text());pid=int(spec['pid']);cid=spec['container_id']
    assert len(cid)==64 and all(x in '0123456789abcdef' for x in cid)
    assert cid in Path(f'/proc/{pid}/cgroup').read_text(), 'PID is not owned by the selected container'
    permitted={'/outputs','/work','/cache','/inputs','/assets','/run'}
    libc=ctypes.CDLL(None,use_errno=True)
    def call(fn,*args):
        result=fn(*args)
        if result<0: raise OSError(ctypes.get_errno(),os.strerror(ctypes.get_errno()))
        return result
    assert os.uname().machine=='x86_64', 'Verified syscall constants are x86_64 only'
    handles=[]
    for m in spec['mounts']:
        assert m['Type']=='bind' and m['Destination'] in permitted
        source=Path(m['Source']).resolve()
        assert source.is_relative_to('/mnt/d/BioPack/formal-study-20261125') and source.is_dir()
        # Clone a detached mount while still in the host namespace; an ordinary
        # bind of a host-namespace directory FD after setns is invalid.
        tree=call(libc.syscall,428,-100,ctypes.c_char_p(os.fsencode(source)),1|os.O_CLOEXEC)
        handles.append((tree,m))
    namespace=os.open(f'/proc/{pid}/ns/mnt',os.O_RDONLY)
    container_root=os.open(f'/proc/{pid}/root',os.O_RDONLY|os.O_DIRECTORY)
    call(libc.setns,namespace,0x00020000)
    os.fchdir(container_root);os.chroot('.');os.chdir('/')
    operations=[]
    for fd,m in handles:
        call(libc.syscall,429,fd,ctypes.c_char_p(b''),-100,ctypes.c_char_p(m['Destination'].encode()),4)
        if not m['RW']:
            call(libc.mount,None,ctypes.c_char_p(m['Destination'].encode()),None,4096|32|1,None)
        operations.append(dict(destination=m['Destination'],read_only=not m['RW'],status='rebound_same_host_directory'))
    os.chdir('/')
    print(json.dumps(dict(status='passed',container_id=cid,pid=pid,operations=operations,algorithm_modified=False)),flush=True)


if __name__=='__main__':main(sys.argv[1])

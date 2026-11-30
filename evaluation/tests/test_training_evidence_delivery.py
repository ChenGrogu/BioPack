"""Archive-boundary fixtures; these bytes are not scientific analyses."""
import pytest
from biopack.common import write_json, sha256
from evaluation.deliver_training_recovery_20261127 import copy_evidence_tree


def receipt(root, path, digest):
    write_json(root / 'result.json', dict(status='passed', outputs={'core': {'path':path,'sha256':digest}}))


def test_registered_binary_output_is_copied_but_input_is_excluded(tmp_path):
    root=tmp_path/'evidence';root.mkdir();dest=tmp_path/'delivery'
    core=root/'embedding.h5ad';core.write_bytes(b'archive-fixture-only')
    (root/'input.h5ad').write_bytes(b'input-not-for-delivery')
    receipt(root,'embedding.h5ad',sha256(core))
    copy_evidence_tree(root,dest)
    assert (dest/'embedding.h5ad').read_bytes()==core.read_bytes()
    assert not (dest/'input.h5ad').exists()


def test_registered_output_cannot_escape_evidence_root(tmp_path):
    root=tmp_path/'evidence';root.mkdir();outside=tmp_path/'external.txt';outside.write_text('fixture')
    receipt(root,'../external.txt',sha256(outside))
    with pytest.raises(Exception,match='escapes evidence tree'):
        copy_evidence_tree(root,tmp_path/'delivery')


def test_modified_output_is_not_archived(tmp_path):
    root=tmp_path/'evidence';root.mkdir();core=root/'output.tsv';core.write_text('original')
    receipt(root,'output.tsv',sha256(core));core.write_text('changed')
    with pytest.raises(Exception,match='Registered output changed'):
        copy_evidence_tree(root,tmp_path/'delivery')


def test_host_inventory_and_work_files_are_excluded(tmp_path):
    root=tmp_path/'evidence';host=root/'host-interruption-01';host.mkdir(parents=True)
    (host/'raw-inventory.json').write_text('{"unrelated":"fixture"}')
    (host/'summary.json').write_text('{"status":"fixture"}')
    work=root/'work';work.mkdir();(work/'internal.json').write_text('{}')
    dest=tmp_path/'delivery';copy_evidence_tree(root,dest)
    assert (dest/'host-interruption-01/summary.json').exists()
    assert not (dest/'host-interruption-01/raw-inventory.json').exists()
    assert not (dest/'work').exists()


def test_local_package_inspection_copy_is_not_redistributed(tmp_path):
    root=tmp_path/'evidence';audit=root/'multivi-package-audit-01'
    package=audit/'scvi/model';package.mkdir(parents=True)
    (package/'_multivi.py').write_text('# third-party inspection fixture')
    (audit/'receipt.json').write_text('{"status":"read_only_source_copy"}')
    dest=tmp_path/'delivery';copy_evidence_tree(root,dest)
    assert (dest/'multivi-package-audit-01/receipt.json').exists()
    assert not (dest/'multivi-package-audit-01/scvi').exists()


def test_reference_helper_and_worker_error_log_are_preserved(tmp_path):
    root=tmp_path/'evidence';code=root/'code';code.mkdir(parents=True)
    (code/'reference.py').write_text('# fixture invokes helper.R')
    (code/'helper.R').write_text('# paired original-call fixture')
    logs=root/'ray-logs';logs.mkdir();(logs/'worker.err').write_text('retained failure fixture')
    dest=tmp_path/'delivery';copy_evidence_tree(root,dest)
    assert (dest/'code/reference.py').read_bytes()==(code/'reference.py').read_bytes()
    assert (dest/'code/helper.R').read_bytes()==(code/'helper.R').read_bytes()
    assert (dest/'ray-logs/worker.err').read_bytes()==(logs/'worker.err').read_bytes()


def test_only_scoped_mount_failure_raw_bytes_are_exported(tmp_path):
    root=tmp_path/'evidence';audit=root/'scpred-mount-failure-audit-01';audit.mkdir(parents=True)
    raw=b'\xff\xfe retained transport bytes'
    (audit/'0-stderr.bin').write_bytes(raw)
    (root/'unrelated.bin').write_bytes(b'not part of approved evidence')
    dest=tmp_path/'delivery';copy_evidence_tree(root,dest)
    assert (dest/'scpred-mount-failure-audit-01/0-stderr.bin').read_bytes()==raw
    assert not (dest/'unrelated.bin').exists()


def runtime_copy_fixture(root):
    root.mkdir();core=root/'core.tsv';core.write_text('retained core')
    copied=root/'runtime-evidence-fixture';copied.mkdir()
    value=dict(status='passed',outputs={'core':dict(path='core.tsv',sha256=sha256(core))})
    write_json(copied/'result.json',value)
    parent=dict(value,original_runtime_reports={'result.json':dict(status='preserved',
        path='runtime-evidence-fixture/result.json',sha256=sha256(copied/'result.json'))})
    write_json(root/'result.json',parent)
    return copied,parent,value


def test_bound_runtime_receipt_resolves_the_verified_canonical_core(tmp_path):
    root=tmp_path/'evidence';copied,_,_=runtime_copy_fixture(root)
    dest=tmp_path/'delivery';copy_evidence_tree(root,dest)
    assert (dest/'core.tsv').read_bytes()==(root/'core.tsv').read_bytes()
    assert (dest/'runtime-evidence-fixture/result.json').read_bytes()==(copied/'result.json').read_bytes()
    assert not (dest/'runtime-evidence-fixture/core.tsv').exists()


def test_unregistered_runtime_receipt_is_rejected(tmp_path):
    root=tmp_path/'evidence';copied,parent,_=runtime_copy_fixture(root)
    parent.pop('original_runtime_reports');write_json(root/'result.json',parent)
    with pytest.raises(Exception,match='Unbound or changed'):copy_evidence_tree(root,tmp_path/'delivery')


def test_changed_runtime_receipt_hash_is_rejected(tmp_path):
    root=tmp_path/'evidence';copied,_,value=runtime_copy_fixture(root)
    value['new_unbound_field']=True;write_json(copied/'result.json',value)
    with pytest.raises(Exception,match='Unbound or changed'):copy_evidence_tree(root,tmp_path/'delivery')


def test_bound_runtime_receipt_cannot_select_a_different_core(tmp_path):
    root=tmp_path/'evidence';copied,parent,value=runtime_copy_fixture(root)
    value['outputs']={'core':dict(path='different.tsv',sha256='0'*64)}
    write_json(copied/'result.json',value)
    parent['original_runtime_reports']['result.json']['sha256']=sha256(copied/'result.json')
    write_json(root/'result.json',parent)
    with pytest.raises(Exception,match='differs from canonical'):copy_evidence_tree(root,tmp_path/'delivery')

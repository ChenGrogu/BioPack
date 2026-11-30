import json
import pytest
from evaluation.formal_resource_summary import read_samples, size_bytes, summarize


def test_docker_decimal_and_binary_units_are_distinct():
    assert size_bytes('1.5 GB') == 1500000000
    assert size_bytes('1.5GiB') == 1610612736
    assert size_bytes(None) is None
    with pytest.raises(Exception, match='Unrecognized'):
        size_bytes('unknown')


def test_only_unfinished_last_append_is_excluded():
    row=dict(timestamp_utc='2026-11-26T00:00:00+00:00', containers=[])
    data=(json.dumps(row)+'\n').encode()+b'{"timestamp_utc":'
    actual, partial=read_samples(data)
    assert actual == [row] and partial
    with pytest.raises(json.JSONDecodeError):
        read_samples(b'{invalid}\n')


def test_missing_measurements_remain_null_and_failures_are_not_dropped():
    rows=summarize('observer', {'status':'failed'}, [dict(timestamp_utc='t', containers=[dict(container_id='id')])])
    assert len(rows)==1
    assert rows[0]['max_observed_docker_memory_bytes'] is None
    assert rows[0]['configured_memory_bytes'] is None
    assert rows[0]['whole_run_peak_rss_bytes'] is None


def test_limits_are_separate_from_observation_and_multicore_percent():
    meta=dict(containers=dict(cid=dict(image_id='sha256:example', configured_limits=dict(Memory=8*1024**3))))
    points=[dict(timestamp_utc=str(i),containers=[dict(container_id='cid',MemUsage=m,CPUPerc=c)])
            for i,m,c in [(1,'2GiB / 8GiB','251.20%'),(2,'1GiB / 8GiB','100.0%')]]
    row=summarize('observer',meta,points)[0]
    assert row['configured_memory_bytes']==8*1024**3
    assert row['max_observed_docker_memory_bytes']==2*1024**3
    assert row['max_observed_cpu_percent']==251.2
    assert row['observed_sample_count']==2
    assert row['integrated_cpu_seconds'] is None

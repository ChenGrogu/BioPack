"""Rebuild the public Docker Hub catalogue without running CSV commands or images.

python scripts/import_published_images.py DockerHub-发布清单.csv images-selected-100-20261212
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'biopack/market/published.json'
ADVISOR = ROOT / 'biopack/advisor/data/catalog.json'
DEVICES = {'CPU': ('CPU', 'cpu'), 'GPU (CUDA 12.1)': ('GPU', 'gpu-cu121')}
PROJECT_HOSTS = {'github.com', 'www.github.com', 'bioconductor.org', 'huggingface.co',
                 'diseaseneurogenomics.github.io', 'www.genetics.ucla.edu'}
FIELDS = ['方法', '软件包', '版本或提交', '设备', '发布状态', '仓库与使用说明', '标签',
          '下载命令', '按摘要下载', '本地 OCI SHA256', '外部资源数', '上游项目', '说明']


def _metadata(oci, descriptor):
    identity = descriptor['digest']
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', identity):
        raise ValueError('Invalid OCI digest')
    path = oci / 'blobs/sha256' / identity[7:]
    data = path.read_bytes()
    if len(data) != descriptor['size'] or hashlib.sha256(data).hexdigest() != identity[7:]:
        raise ValueError('OCI metadata does not match descriptor')
    return json.loads(data)


def _size(oci, descriptor):
    """Compressed bytes for one linux/amd64 image, excluding index and attestations."""
    index = _metadata(oci, descriptor)
    matches = [d for d in index['manifests']
               if d.get('platform') == {'os': 'linux', 'architecture': 'amd64'}]
    if len(matches) != 1:
        raise ValueError('Expected exactly one linux/amd64 image')
    manifest = _metadata(oci, matches[0])
    sizes = {}
    for entry in [manifest['config'], *manifest['layers']]:
        digest, size = entry['digest'], entry['size']
        if (not re.fullmatch(r'sha256:[a-f0-9]{64}', digest) or type(size) is not int
                or size <= 0 or sizes.get(digest, size) != size):
            raise ValueError('Invalid OCI content descriptor')
        sizes[digest] = size
    return sum(sizes.values())


def _image(row, oci, descriptors, methods):
    package, version = row['软件包'], row['版本或提交']
    if not re.fullmatch(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*', package):
        raise ValueError('Invalid package name')
    slug = package.lower()
    repository = 'chengrogu/biopack-' + slug
    device, variant = DEVICES[row['设备']]
    digest, tag = row['本地 OCI SHA256'], row['标签']
    if (row['仓库与使用说明'] != 'https://hub.docker.com/r/' + repository
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', tag)
            or not re.fullmatch(re.escape(version + '-' + variant) + r'-r[1-9][0-9]*', tag)
            or row['下载命令'] != f'docker pull {repository}:{tag}'
            or row['按摘要下载'] != f'docker pull {repository}@{digest}'):
        raise ValueError('Inconsistent Docker Hub references')
    upstream = row['上游项目']
    link = re.fullmatch(r'https?://([A-Za-z0-9.-]+)/[A-Za-z0-9._/-]+', upstream)
    if not link or link[1] not in PROJECT_HOSTS or '..' in upstream.split('/'):
        raise ValueError('Expected a public upstream project URL')
    if not re.fullmatch('[0-9]+', row['外部资源数']):
        raise ValueError('Invalid external resource count')
    descriptor = descriptors[digest]
    annotations = descriptor['annotations']
    title = annotations['org.opencontainers.image.title']
    if (title.replace(' | ', ' / ') != row['方法']
            or annotations['org.opencontainers.image.version'] != version
            or annotations['org.biopack.device'] != device.lower()
            or not annotations['org.opencontainers.image.ref.name'].startswith(f'{slug}-{device.lower()}-')):
        raise ValueError('CSV and OCI identities disagree')
    entries = [methods[name] for name in title.split(' | ')]
    return {
        'id': slug + ('-gpu' if device == 'GPU' else ''),
        'name': row['方法'], 'package': package, 'version': version, 'device': device,
        'repository': repository, 'tag': tag, 'digest': digest,
        'external_resources': int(row['外部资源数']), 'upstream': upstream,
        'size_bytes': _size(oci, descriptor),
        'description': '、'.join(dict.fromkeys(m['category'] for m in entries)),
        'domains': list(dict.fromkeys(d for m in entries for d in m['domains'])),
    }


def build_catalog(source: Path, oci: Path):
    index = json.loads((oci / 'index.json').read_bytes())
    descriptors = {d['digest']: d for d in index['manifests']}
    if len(descriptors) != len(index['manifests']):
        raise ValueError('Ambiguous OCI index')
    methods = {m['method_name']: m for m in json.loads(ADVISOR.read_bytes())['methods']}
    images = {}
    with source.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError('Unexpected publication CSV header')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'Invalid CSV record on line {reader.line_num}')
            if row['发布状态'] == '暂缓发布':
                continue
            if row['发布状态'] != '已发布':
                raise ValueError(f'Unknown publication status on line {reader.line_num}')
            try:
                image = _image(row, oci, descriptors, methods)
            except (ValueError, KeyError) as exc:
                raise ValueError(f'Invalid publication on line {reader.line_num}: {exc}') from exc
            if image['id'] in images:
                raise ValueError(f'Duplicate image ID on line {reader.line_num}')
            images[image['id']] = image
    if not images:
        raise ValueError('No published images')
    return list(images.values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('oci', type=Path)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    images = build_catalog(args.csv, args.oci)
    args.output.write_text(json.dumps(images, ensure_ascii=False, indent=2) + '\n',
                           encoding='utf-8', newline='\n')
    print(f'{len(images)} published images, {len({m["repository"] for m in images})} repositories')

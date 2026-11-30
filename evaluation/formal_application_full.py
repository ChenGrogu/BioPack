"""Whole-capture application-paper cases; old development trials stay intact.

Only the two explicitly selected preparation steps are packaged. The two papers
give version evidence, not a claim that their cohorts or conclusions reproduce.
"""
import argparse
import copy
from pathlib import Path
import shutil
import sys
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.validation import validate_inputs

STUDY = Path('D:/BioPack/formal-study-20261125')
PRIOR = Path('D:/BioPack/paper-knowledge-20261124')
CONTRACTS = ['cell_qc/rna_counts@1.0.0', 'expression_normalization/library_log1p@1.0.0']
DATASETS = ('10k_PBMC_Multiome_nextgem_Chromium_X', 'pbmc_granulocyte_sorted_10k')


def prepare():
    out = STUDY/'application-full-selection-01'
    out.mkdir(exist_ok=False)
    data = out/'data'; data.mkdir()
    papers = out/'papers'; papers.mkdir()
    refs = out/'reference'; refs.mkdir()
    shutil.copyfile(ROOT/'evaluation/paper_knowledge_reference.py', refs/'scanpy_original.py')
    shutil.copyfile(PRIOR/'knowledge-from-excel.json', out/'knowledge-from-excel.json')
    requests = {cid: [] for cid in CONTRACTS}
    datasets = []
    for index, name in enumerate(DATASETS):
        source = STUDY/'multiome-data-02'/name
        provenance = read_json(source/'preparation.json')
        descriptor = read_json(source/'modalities.json')['rna']
        original = source/descriptor['path']
        require(sha256(original) == descriptor['sha256'], 'E_CHECKSUM', 'Prepared whole RNA input changed')
        destination = data/(name+'.h5ad')
        shutil.copyfile(original, destination)
        require(sha256(destination) == descriptor['sha256'], 'E_CHECKSUM', 'Copy changed data')
        descriptor['path'] = destination.name
        for operation, cid, params in [('qc', CONTRACTS[0], dict(min_counts=1000, min_genes=200)),
                                        ('normalize', CONTRACTS[1], dict(target_sum=10000))]:
            request = dict(protocol_version='1.0.0', contract_id=cid,
                           inputs={'matrix': copy.deepcopy(descriptor)}, parameters=params,
                           execution=dict(seed=17, cpus=2, memory_mb=4096, timeout_seconds=1800, network=False))
            path = data/f'{operation}-{index}.json'
            write_json(path, request)
            _, loaded = validate_inputs(request, data); del loaded
            requests[cid].append(str(path))
        datasets.append(dict(id=name, shape=provenance['retained_cells_genes_peaks'][:2],
            source=str(source/'preparation.json'), source_receipt_sha256=sha256(source/'preparation.json'),
            path=str(destination), sha256=descriptor['sha256'],
            selection='Every source-filtered cell with both modalities observed and every nonzero RNA feature; no additional random, cell-count or top-gene subset.'))
    cases = []
    for name, doi, version in [('analysis', '10.3389/fimmu.2024.1366096', '1.9.1'),
                                ('wet_dry', '10.1038/s41467-025-67725-1', '1.9.6')]:
        pdf = papers/(name+'.pdf'); shutil.copyfile(PRIOR/'papers'/(name+'.pdf'), pdf)
        goal = (f'应用论文完整真实数据开发案例，论文 DOI {doi}。仅封装论文使用的 Scanpy RNA counts QC 与 library normalization/log1p '
            '两个准备步骤，两个标准接口作为同一方法的流程标签，兼容时共享一个镜像。核对 PDF 版本与知识库关联的历史源代码，'
            f'本案例预期 Scanpy {version}，不能用当前最新版替代。保持论文明确给出的 NumPy/pandas 版本。'
            '其他软件和其他主流流程仍记录文档中的版本和资源缺口，本轮不构建。'
            '这是论文方法在新数据上的使用，不是重现论文队列或完整生物学结果。QC 只返回公共请求定义的指标和保留掩码；'
            '不声称包括线粒体/双细胞等全部论文 QC。归一化独立接收原 counts，不偷偷应用另一请求的掩码。'
            'target_sum=10000 是公共请求指定值，不把论文主分析的 target_sum=None 说成同一参数。'
            '输入为全部公开捕获的细胞和非零 RNA 特征，禁止截小数据以通过测试。')
        manifest = dict(sources=[dict(id=name+'_paper', kind='pdf', path=str(pdf))], goal=goal,
            target=dict(os='linux', architecture='amd64', device='cpu', offline=True),
            follow_paper_repositories=False,
            method_knowledge=dict(enabled=True, catalog_file=str(out/'knowledge-from-excel.json'), methods=['Scanpy'], max_repositories=1),
            validation_requests=requests)
        path = out/(name+'-sources.yaml')
        path.write_text(yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding='utf8')
        cases.append(dict(id=name, doi=doi, scanpy_version=version, pdf=str(pdf), pdf_sha256=sha256(pdf), manifest=str(path), manifest_sha256=sha256(path)))
    config = dict(model=dict(provider='codex', model='gpt-6-astra', max_calls=12, timeout_seconds=420, max_prompt_chars=700000),
        interfaces=dict(version='1.0.0', mode='defaults', contracts=[], preferred_contracts=CONTRACTS),
        base_image='biopack/formal-application-base:c080cf59db52b4b9',
        environment_reuse='off', shared_images='compatible', python_environment='isolated', max_repairs=3,
        build_timeout_seconds=1800, minimum_build_free_bytes=4294967296,
        storage_probe_paths=[str(ROOT/'.runtime/annotation-20261125/wsl')],
        export=True, register=False,
        sif_builder_image='sha256:12b1b490beaba0ecbd7dc8fdac17af0f9eb5d027a6717af66198b4a0fb83b6d1', sif_tmpfs_mb=4096)
    (out/'config.yaml').write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding='utf8')
    files = {str(p): sha256(p) for p in out.rglob('*') if p.is_file()}
    write_json(out/'protocol.json', dict(status='prepared_not_run', stage='application_development_full_data',
        selected_before_new_generation=True, formal_heldout=False, cases=cases, datasets=datasets, files=files,
        base_image_id='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064',
        reference_tolerances=dict(qc='exact IDs, counts, detected features and mask', normalized_rtol=1e-6, normalized_atol=1e-8),
        human_adapter_edits_allowed=False, cost=None,
        limitations=['Previously used development papers; no unseen-paper success claim.',
            'Two different whole PBMC captures, not either paper original cohort; donor independence not established.',
            'QC and normalization are selected preparation steps, not the whole paper or full biological analysis.',
            'Two Scanpy versions are one method family, not two competing algorithms.',
            'Generation, source preparation, build, runtime, independent comparison and user corrections stay separate.']))
    print(out, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('stage', choices=['prepare'])
    parser.parse_args(); prepare()

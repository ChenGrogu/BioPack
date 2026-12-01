"""Assemble a new manuscript only from terminal, linked study evidence.

This reporting step never changes experimental decisions or reference results.
The older manuscript remains a historical document.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse, collections, hashlib, json, re, shutil

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def linked(record):
    path = Path(record['path'])
    assert sha(path) == record['sha256'], 'Evidence changed: ' + str(path)
    return read(path)


def main():
    parser = argparse.ArgumentParser()
    for name in ('acceptance', 'figure2', 'figure3', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    accepted = read(args.acceptance)
    assert accepted['status'] == 'passed_local_capability_delivery'
    summary = linked(accepted['methods']['summary'])
    index = linked(accepted['methods']['image_index'])
    reuse = linked(accepted['same_request_reuse'])
    assert reuse['runtime_checks']==36 and reuse['unique_method_input_pairs']==18
    assert summary['complete'] == summary['denominator'] == 14
    assert all(row['status'] not in ('running', 'queued') for row in summary['attempts'])
    cases = {name: linked(case['analysis']) for name, case in accepted['paper_cases'].items()}
    assert all(case['complete_real_inputs'] == 2 for case in cases.values())
    figures = {name: Path(getattr(args, name)) for name in ('figure2', 'figure3')}
    qa = {name: read(path / 'qa.json') for name, path in figures.items()}
    for name, path in figures.items():
        assert (path / (name + '.pdf')).is_file()
        assert (path / 'caption.md').is_file()
        review=read(path / 'visual-review.json')
        assert review['status']=='passed_visual_review'
    assert qa['figure3']['plotted']['recent_tested_genes'] == 19129
    assert qa['figure3']['plotted']['recent_genes_fdr_below_005'] == 0
    assert qa['figure3']['plotted']['historical_retained_cells'] == 7708
    output = Path(args.output)
    output.mkdir(exist_ok=False)
    images = index['unique_oci_images']
    recent_minutes = cases['recent']['source_to_delivery_seconds'] / 60
    historical = cases['historical']
    if historical.get('source_to_delivery_seconds') is not None:
        historical_timing = f"The recorded source-to-qualification interval was {historical['source_to_delivery_seconds']/60:.1f} min."
    else:
        assert historical['attempt_type'] == 'development_artifact_recovery'
        historical_timing = (
            f"After the Docker-qualified attempt failed during SIF conversion, a separate artifact recovery and qualification took "
            f"{historical['recovery_elapsed_seconds']/60:.1f} min. It reused the unchanged adapter and OCI image without a new model call; "
            "this interval is not a successful source-to-container packaging time."
        )
    statuses = collections.Counter(row['status'] for row in summary['attempts'])
    attempts_description = '; '.join(f'{key}: {value}' for key, value in sorted(statuses.items()))
    abstract = f"""Published omics methods can be difficult to reuse because executable entry points, software versions and data requirements are distributed across papers, repositories and documentation. We present BioPack, an agent-assisted system that turns selected analysis workflows into reusable container packages. BioPack links source evidence to versioned input/output specifications, generates adapters, prepares environments, and checks execution within defined resource and repair budgets. Each package contains Docker and Singularity images, software inventories, standard commands and validation records, and can run offline without a language model. In a development capability study, 14 of 14 selected workflows spanning single-cell and bulk transcriptomics, chromatin accessibility, paired multiomics and spatial transcriptomics completed the required real-data execution and original-method comparisons. Their deliveries used {images} distinct container environments. Two application-paper cases demonstrated selected recent and historical analysis routes on complete public inputs. Failed attempts, repairs and runtime limitations were retained separately. These results describe completed capability, rather than autonomous success on unseen methods. BioPack provides reusable infrastructure for routine analysis, environment recovery and method benchmarking under shared data requirements."""
    assert len(abstract.split()) <= 200
    context = (ROOT / 'docs/manuscript-context-capability-20261130.md').read_text(encoding='utf8')
    intro = context.split('## Introduction\n\n', 1)[1].split('\n## Discussion', 1)[0].strip()
    discussion = context.split('## Discussion\n\n', 1)[1].strip()
    design = """BioPack separates source discovery, interface matching, adaptation, container transport and result validation (Figure 1). The user supplies one or more papers or repositories, the desired common workflow, available data and a target environment through the web interface or command line. Papers and repositories can describe different implementations, so their relationship and version evidence are retained explicitly. Version-aware retrieval and lightweight linked records help locate documentation, code and reusable environments. Retrieved content is evidence for preparation, not permission to override project instructions.

An interface specifies the analysis goal, input roles and data meanings, required outputs and execution protocol. The controller can use a default specification or a user-defined, versioned specification. Requests identify the interface, data, parameters and resource settings; method selection remains external. Consequently, methods promise request interchangeability only when they implement the same interface and its scientific prerequisites are met. The implementation checks identities, matrix axes, expression or accessibility scales, genomic coordinates, sample units and explicit cross-modal mappings. A shared file format alone does not establish compatibility.

The agent generates an adapter only after matching a callable entry point. Generated scientific code runs in containers, with bounded execution and repair attempts. Installation and API compatibility changes are distinguished from changes to the original algorithm. A frozen interface or independent comparator cannot be weakened to accommodate a method. Common workflows are grouped under a method; compatible workflows can share an image, while incompatible dependencies can use separate environments. Version inventories and image identifiers support later reuse.

All method images expose describe, validate and run operations and produce structured results, provenance and logs. Docker construction precedes native SIF conversion. The standalone launcher uses the same request structure, and completed analyses run with networking disabled and without model credentials. Build, execution, interface checks, original-method agreement and individual runtime results remain separate records. The catalogue and method knowledge base also retain draft definitions and unverified entries; their presence is not counted as a runnable capability."""
    results = f"""## Results

### Representative omics workflows

The fixed capability collection contained 14 workflows across six groups (Table 1; Figure 2). All 14 reached the specified real-data and original-method agreement endpoint after the recorded development process. The collection comprised Scanpy and SingleR for single-cell RNA analysis [@scanpy; @singler], Signac and SnapATAC2 for single-cell ATAC analysis [@signac; @snapatac2], Seurat weighted nearest neighbors and MultiVI for paired RNA–ATAC analysis [@seurat_wnn; @multivi], Tangram and Squidpy for spatial RNA analysis [@tangram; @squidpy], PyDESeq2, edgeR and limma–voom for bulk RNA analysis [@pydeseq2; @edger_v4; @voom], and MACS3, featureCounts and deepTools for bulk ATAC analysis [@macs3; @featurecounts; @deeptools]. The accepted method packages referenced {images} distinct OCI images; method count and image count were therefore reported separately.

The examples used complete declared public inputs, including large sparse paired matrices and complete BAM files. Independent reference scripts called the original software without the generated adapter. Acceptance compared identities and workflow-specific outputs under fixed tolerances, rather than requiring different algorithms to produce the same result. Docker execution and native SingularityCE-helper execution were recorded separately. The 14/14 completion fraction describes the available development-qualified workflows, including repairs and reused environments. It does not estimate the probability of autonomous success for an unseen repository. The historical second-input MultiVI disagreement remains recorded alongside the later separately frozen reference repeat.

### Execution records and reusable packages

The supplement retains {summary['attempt_rows']} source-packaging, preflight or recovery records associated with this capability follow-up and the paper cases, including failed and superseded attempts. These records are not 14 independent autonomous trials, and recovery records do not add new methods. One worker exited during its initial frozen-file check before producing a report; a retrospective audit links its original logs without inventing missing timestamps. Source-to-validation, queue, conversion and existing-image analysis times are kept as distinct endpoints (Figure 2; Supplementary Tables). Missing measurements and unavailable monetary costs remain missing. The attempt table also records source navigation errors, dependency or API failures, resource limits, and host-path or artifact-delivery problems. This separation makes a successful build distinguishable from a usable scientific package.

Method deliveries contain images, measured software inventories, interface definitions, examples and checksum indexes. A common external runner selects the method while retaining the request and inputs within a compatible interface. A separately retained reuse demonstration covered annotation and bulk-RNA differential analysis, each with three methods, three inputs and two runtimes: all 36 runtime checks passed, representing 18 method–input pairs. The original increment comprised 20 new executions and 16 reused results; this evidence does not add methods to the fixed capability denominator or define a biological ranking. Additional standalone launcher checks have their own receipts and are not inferred from a controller-mediated run.

### Recent and historical application papers

The recent case selected a bulk RNA route from an organoid study of spinal muscular atrophy [@application_wet_dry]. BioPack retained edgeR 4.0.2 and used the complete public matrix of 31 cultures and 19,417 genes, together with a complete 16-culture treatment cohort from the same study. Filtering interpretation and the cell-line design were declared reconstruction choices. Both inputs completed Docker and SIF execution with independent original-method agreement. The source-to-qualification interval was {recent_minutes:.1f} min using a prepared environment; cold environment preparation was not included. Figure 3a displays all 19,129 tested genes from the primary input. No gene met an adjusted P-value threshold of 0.05 in this declared comparison; the output is an execution example, not a claim to reproduce the paper's biological findings. Unavailable details for the paper's other single-cell and pseudobulk routes remain unresolved.

The historical case selected a reprocessing route from a 2020 analysis [@historical_application], retaining Scanpy 1.4.3, R Harmony and a traceable prepublication scanpy-scripts version. The accessible complete Baron input contained 8,569 cells and 20,125 genes; the second input was the complete fourth-donor cohort. The route performed quality filtering, expression processing, dimensionality reduction, Harmony correction, neighborhood construction, UMAP and clustering. The primary output retained 7,708 cells, shown with the original Leiden partition in Figure 3b. Both inputs passed Docker and SIF original-method comparisons. {historical_timing} The author's unavailable feature space and unrecorded exact dependency lock were not treated as recovered facts. Neither case constitutes reproduction of the entire paper."""
    methods = """The 14-workflow selection was fixed before the remaining capability runs but was assembled during development, rather than sampled as a held-out benchmark. The study combined existing adapters and development-assisted packaging; all attempts and interventions were retained. Single-cell foundation models and human packaging controls were outside the final study. Source commits, data receipts, parameters, random seeds, execution budgets and comparison rules were frozen for each recorded attempt. Changing controller code required a new attempt. Newly recorded WNN, deepTools and paper-case packaging used the configured Codex model identifier gpt-6-astra, with at most 12 calls and three repair iterations; token, model-call and whole-job limits are specified separately in Supplementary Methods and per-attempt records.

Public experimental data were used for scientific execution; synthetic fixtures were restricted to structural and negative checks. Complete cohorts from one study were not counted as independent studies. Input conversion retained source identities and declared count units. Independent reference programs were withheld from generation and did not import the tested adapter. Acceptance concerned fidelity to the selected original implementation, not predictive superiority or biological validity.

Analyses used Linux CPU containers on the recorded project WSL host. Inputs and existing assets were read-only, analysis networking was disabled, and CPU, memory and timeout settings were recorded separately from measured usage. Native SIF execution was qualified in a non-root SingularityCE helper; direct target-HPC execution and other untested runtimes remained unverified. Queue time, prepared-environment reuse and separate artifact recovery were not pooled into a cold autonomous packaging time. Supplementary Methods provide the exact case definitions, compatibility decisions, numerical serialization rule and historical reference limitations."""
    article = (
        '# BioPack: reusable containers for omics methods from papers and repositories\n\n'
        '## Abstract\n\n' + abstract + '\n\n## Introduction\n\n' + intro
        + '\n\n## Design and implementation\n\n' + design + '\n\n' + results
        + '\n\n## Materials and methods\n\n' + methods
        + '\n\n## Discussion\n\n' + discussion
        + '\n\n## Code and data availability\n\n'
        'The accompanying source and wheel archives, method image index, public-data receipts and study evidence archive identify the exact local delivery. '
        'A permanent public release, archive identifier and final software licence must be supplied before submission. '
        'No inaccessible or nonexistent public archive is claimed in this draft.\n'
    )
    bib = ROOT / 'artifacts/gpb-capability-execution-20261130/manuscript-consolidation-02/references.bib'
    bibliography = bib.read_text(encoding='utf8')
    keys = set(re.findall(r'@\w+\{([^,]+),', bibliography))
    used = set(re.findall(r'@([A-Za-z0-9_]+)', article))
    assert used <= keys, used - keys
    (output / 'manuscript.md').write_text(article, encoding='utf8')
    (output / 'abstract.md').write_text(abstract + '\n', encoding='utf8')
    shutil.copyfile(bib, output / 'references.bib')
    supplement=(ROOT / 'docs/manuscript-methods-capability-20261130.md').read_text(encoding='utf8')
    supplement=supplement.replace('Writing status: methods text prepared while the remaining runs are in progress. Results are supplied only by the final machine-readable snapshot.',
        'Writing status: methods supplied with the terminal evidence-linked capability manuscript. Results are supplied by the final machine-readable snapshot.')
    (output / 'supplementary-methods.md').write_text(supplement,encoding='utf8')
    # Readable labels translate recorded workflow identifiers; versions remain
    # direct transcriptions. Full interface identifiers stay in the supplement.
    group_names={'scrna':'Single-cell RNA','scatac':'Single-cell ATAC','rna_atac':'RNA–ATAC multiome','spatial':'Spatial RNA','bulk_rna':'Bulk RNA','bulk_atac':'Bulk ATAC'}
    workflow_names={'preprocess_cluster':'Expression processing and clustering','reference_annotation':'Reference-based cell annotation',
        'atac_embedding':'Accessibility embedding','paired_rna_atac_integration':'Paired multimodal representation',
        'rna_spatial_mapping':'Reference-population spatial mapping','spatial_neighbourhood':'Spatial neighborhood enrichment',
        'differential_expression':'Replicate-aware differential expression','peak_calling':'Accessibility peak calling',
        'region_counting':'Counting over fixed regions','coverage_signal':'Read coverage signal'}
    table = ['# Table 1. Selected workflow capabilities', '', '| Group | Method | Version | Common workflow |', '|---|---|---|---|']
    for row in index['methods']:
        values = [group_names[row['group']],row['method'],row.get('version') or 'Not recorded',workflow_names[row['workflow']]]
        table.append('| ' + ' | '.join(str(v).replace('|', '/') for v in values) + ' |')
    table += ['', 'All rows refer to the accepted development-qualified workflow, not every function in its source package. Full input/output interface identifiers and data requirements are supplied in the supplementary method/interface table. Runtime and standalone-launcher receipts remain separate.']
    (output / 'table1.md').write_text('\n'.join(table) + '\n', encoding='utf8')
    figure1=ROOT/'figures/gpb-20261129-original-editable/BioPack_original_editable_text.svg'
    assert figure1.is_file()
    caption1='Figure 1. BioPack preparation and reuse of omics method packages. (a) The agent reads paper and repository evidence, matches a defined interface, prepares an adapter and environment, and uses execution feedback within a bounded repair process. The delivered package retains code, input/output specifications, assets and execution records. Independent calls to the original method provide a separate fidelity check. Container formats and backend symbols indicate the supported execution architecture; actual runtime qualification is reported per method. (b) A package supports individual analysis and comparison with methods that satisfy the same interface and data prerequisites. The request and result reader can be reused while the external method selection changes. The illustration contains no measured data. The previously selected artwork and editable text are unchanged.'
    (output / 'figure-captions.md').write_text(caption1+'\n\n'+'\n\n'.join((path / 'caption.md').read_text(encoding='utf8') for path in figures.values()), encoding='utf8')
    (output / 'figures-index.json').write_text(json.dumps(dict(figure1=dict(path=str(figure1),sha256=sha(figure1),artwork='Previously selected embedded bitmap, with editable text; unchanged'),
        **{name:dict(path=str(path.resolve()),qa_sha256=sha(path/'qa.json'),visual_review_sha256=sha(path/'visual-review.json')) for name,path in figures.items()}),indent=2)+'\n',encoding='utf8')
    (output / 'submission-items.md').write_text(
        '# Before submission\n\n'
        '- Confirm author names, affiliations, contributions and corresponding author.\n'
        '- Suggested running head: BioPack for reusable omics methods; keywords: containers, reproducibility, omics, software reuse, benchmarking.\n'
        '- GPB Application note target: 4–6 pages; abstract no more than 200 words, without citations or abbreviations. Official guide: https://academic.oup.com/gpb/pages/general-instructions (checked 2026-11-30).\n'
        '- Supply actual funding, conflicts, acknowledgements and any applicable data/ethics statements.\n'
        '- Choose the software licence and publish the tested release plus permanent evidence/data locations; replace the draft availability paragraph.\n'
        '- Complete author review and journal formatting; retain all declared development and runtime limits.\n'
        '- Figure 1 remains the previously approved framework. Figures 2 and 3 have development visual-review receipts; author review remains required.\n\n'
        'These are submission metadata and review items, not fabricated scientific results. No human-control or foundation-model experiment is pending.\n', encoding='utf8')
    report = dict(status='assembled_evidence_linked_manuscript_draft', created_utc=datetime.now(timezone.utc).isoformat(),
        acceptance=dict(path=str(Path(args.acceptance).resolve()), sha256=sha(args.acceptance)),
        facts=dict(methods=14, complete=14, distinct_oci_images=images, paper_routes=2, attempt_rows=summary['attempt_rows'], attempt_statuses=dict(statuses)),
        attempt_status_description=attempts_description, cited_keys=sorted(used), bibliography_sha256=sha(bib),
        figures={name: dict(path=str(path), qa_sha256=sha(path/'qa.json')) for name,path in figures.items()},
        word_count=len(article.split()), abstract_words=len(abstract.split()), script_sha256=sha(__file__),
        submission_ready=False, remaining='Author metadata, licence/permanent release, author review and final journal formatting')
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    (output / 'checksums.json').write_text(json.dumps({p.name:sha(p) for p in output.iterdir() if p.is_file()}, indent=2)+'\n', encoding='utf8')
    print(report['status'], report['word_count'], 'words')


if __name__ == '__main__':
    main()

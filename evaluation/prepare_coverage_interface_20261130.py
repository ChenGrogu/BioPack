"""Register a reusable coverage interface; no scheduler changes or frozen overrides."""
from pathlib import Path
import copy,json
ROOT=Path(__file__).resolve().parents[1]/'.development/gpb-0.8.4rc10'

def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def main():
    rel=Path('extensions/genomic_coverage/bulk_paired_read_bins');out=ROOT/rel
    assert not out.exists()
    previous=ROOT/'task_specs/peak_calling/bulk_paired_alignment_v2'
    inp=read(previous/'input.schema.json')
    inp['properties']['alignment']['properties']['signal_unit']={'const':'aligned_read'}
    params={'type':'object','properties':{'bin_size':{'type':'integer','minimum':1,'maximum':100000},
        'normalization':{'const':'none'},'extend_reads':{'const':False},'tn5_shift':{'const':'not_applied'}},
        'required':['bin_size','normalization','extend_reads','tn5_shift'],'additionalProperties':False}
    output=read(previous/'output.schema.json');output['properties']['path']={'const':'coverage.tsv'}
    output['properties']['semantic_type']={'const':'aligned_read_coverage'}
    spec=copy.deepcopy(read(previous/'spec.json'))
    spec.update(task_id='genomic_coverage',profile_id='bulk_paired_read_bins',schema_version='1.0.0',
        contract_id='genomic_coverage/bulk_paired_read_bins@1.0.0',
        name={'en':'Bulk ATAC aligned-read coverage in fixed genome bins','zh':'bulk ATAC 固定基因组窗口读段覆盖'},
        aliases=['coverage track','aligned-read coverage'],domains=['bulk_atac'],priority='extension',lifecycle='draft',
        goal='Generate unnormalized coverage tracks from already filtered paired ATAC alignments.',
        scope='Count each aligned read once per overlapping fixed bin, with aligned CIGAR blocks, no fragment-span extension, Tn5 shift, centering or smoothing. Retain every base/bin of the declared chromosomes, including zeros; adjacent bins with equal counts may be merged.',
        excludes='Peak calling, fixed-peak matrix quantification, fragment-overlap counts, insertion counts, normalized tracks and FASTQ processing.',
        input_schema=(rel/'input.schema.json').as_posix(),parameter_schema=(rel/'parameters.schema.json').as_posix(),output_schema=(rel/'output.schema.json').as_posix(),
        outputs={'core':{'semantic_type':'aligned_read_coverage','format':'tsv','fields':['sample_id','chrom','start','end','value','unit','assembly'],
            'order':'Lexical chromosome then ascending zero-based half-open coordinates; complete nonoverlapping chromosome partition.',
            'units':'Integer aligned-read overlaps per requested bin; both mates count separately. Longer equal-value runs represent identical individual bin counts, not a summed interval count.',
            'missing':'Zero coverage explicit; null/nonfinite/negative/fractional values and omitted intervals rejected.',
            'bounds':'Coordinates within declared genome sizes and requested bin lattice, except terminal chromosome ends.'}},
        semantic_constraints=[
            'Same physical BAM may support different counting profiles; descriptor signal_unit explicitly declares aligned_read here.',
            'BAM coordinate sorting, complete checksum, dictionary and bounded probes checked; full read filtering audits remain separate evidence.',
            'Pre-existing paired primary mapped quality-pass duplicate-removed alignments; no further MAPQ or duplicate removal.',
            'Each mate is an aligned-read observation, never relabelled as one paired fragment.',
            'All declared chromosomes retained, same sample/assembly identity; no random, depth or region subsampling.',
            'Reference header/size compatibility required; zero-based half-open intervals, finite integer raw counts.',
            'A method may generate an index in its writable work directory from the exact read-only input bytes; it must record this and cannot rely on an undeclared adjacent index.'
        ],
        assets={'required_roles':['genome_sizes'],'policy':'Versioned reference chromosome sizes are standard request data; no algorithm-specific model required.'},
        allowed_conversions=['Generate a BAM index without modifying alignments.','Remove zero-read header contigs outside the explicitly declared chromosome domain.','Sort rows lexically and merge equal adjacent bins without summing counts.','Convert native bedGraph to the typed core TSV; retain native track as supplementary data.'],
        forbidden_conversions=['Implicit Tn5 shift','Fragment extension','CPM/RPKM normalization under raw-count labels','Dropping zero bins','Counts called biological replicate-level differential effects'],
        validators={'input':'biopack.coverage_signal:validate_input','output':'biopack.coverage_signal:validate_output'},
        examples=[],definition_gaps=[],validation_gaps=['Real-data container runs and independent original comparison pending; lifecycle remains draft.'],
        basis=['https://deeptools.readthedocs.io/en/3.5.6/content/tools/bamCoverage.html','https://github.com/deeptools/deepTools/blob/ea0f68bb4a1587d713dacb3791861308751ef7d0/deeptools/bamCoverage.py'],
        history=[{'version':'1.0.0','change':'Explicit read-overlap coverage profile; no previous contract changed.'}],
        compatibility='Exact interface ID, raw scale, aligned-read counting unit and full chromosome coverage semantics only.')
    spec['inputs'][0]['unit']='aligned read';spec['inputs'][0]['organization']='Read-only BAM; index generated explicitly in per-job work if needed.'
    for name,value in [('spec.json',spec),('input.schema.json',inp),('parameters.schema.json',params),('output.schema.json',output)]:write(out/name,value)
    p=ROOT/'taxonomy/extensions.json';registry=read(p);registry['specs'].append((rel/'spec.json').as_posix());write(p,registry)
    print(spec['contract_id'])

if __name__=='__main__':main()

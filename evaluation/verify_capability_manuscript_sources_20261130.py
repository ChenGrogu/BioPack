"""Resolve current prose citations and preserve an additive writing snapshot."""
from pathlib import Path
import hashlib,json,re
ROOT=Path(__file__).resolve().parents[1]

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    documents=[ROOT/'docs'/name for name in ['manuscript-outline.md','manuscript-methods-capability-20261130.md','manuscript-context-capability-20261130.md']]
    sources=[ROOT/'research/manuscript-references-20261126/manuscript-03/references.bib',ROOT/'research/manuscript-references-20261130/verified-01/references.bib']
    entries={};origins={}
    for path in sources:
        s=path.read_text(encoding='utf8');matches=list(re.finditer(r'(?m)^@\w+\{([^,]+),',s))
        for i,m in enumerate(matches):
            key=m.group(1);assert key not in entries, 'Duplicate reference key'
            entries[key]=s[m.start():matches[i+1].start() if i+1<len(matches) else len(s)].strip()
            origins[key]=str(path)
    cited=set();links=[]
    for doc in documents:
        content=doc.read_text(encoding='utf8');cited.update(re.findall(r'@([a-z][a-z0-9_]+)',content))
        for target in re.findall(r'\]\(([^)]+)\)',content):
            if target.startswith(('https://','http://','#')):continue
            path=(doc.parent/target.split('#')[0]).resolve();assert path.is_file(), str(path)
            links.append(dict(document=str(doc.relative_to(ROOT)),target=target))
    assert cited<=entries.keys(), sorted(cited-entries.keys())
    out=ROOT/'artifacts/gpb-capability-execution-20261130/manuscript-consolidation-02';out.mkdir(exist_ok=False)
    (out/'references.bib').write_text('\n\n'.join(entries[k] for k in sorted(cited))+'\n',encoding='utf8')
    report=dict(status='passed_citation_and_local_link_check',documents={str(p.relative_to(ROOT)):sha(p) for p in documents},
        cited_keys=sorted(cited),reference_sources={k:origins[k] for k in sorted(cited)},bibliography_sources={str(p):sha(p) for p in sources},
        local_links=links,scope='Prose/citation snapshot, not completed experimental Results or a submission-ready manuscript')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(report['status'],len(cited),'citations',len(links),'local links')

if __name__=='__main__':main()

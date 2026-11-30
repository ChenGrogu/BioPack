"""Read the project's literature workbook without executing formulas or macros."""
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime,timedelta
from pathlib import Path
from biopack.common import require

HEADERS={'方法ID':'method_id','方法/系列':'method_name','主类别':'category','组学标签':'domains','主要用途':'main_use',
 '主论文年份':'publication_year','期刊':'journal','主论文被引次数':'citation_count','引用数据库':'citation_source','引用采集日期':'citation_retrieved_on',
 '主论文题名':'paper_title','DOI':'primary_doi','论文':'paper_url','项目/代码':'code_url','项目/代码URL':'code_url',
 '官方说明文档':'official_docs_url','官方文档URL':'official_docs_url','平台/实现语言':'platform','GPU需求':'gpu_requirement',
 '最新可查软件版本':'latest_version','版本渠道/性质':'version_kind','软件信息核查日':'software_checked_on',
 '输入数据语义':'input_data','输出数据语义':'output_data','其他主要用途/标签':'secondary_tasks','配对条件':'pairing','外部资产':'assets',
 '别名':'aliases','版本对应实现/组件':'version_component','版本来源':'version_source','GPU条件与依据范围':'gpu_notes',
 'GPU证据URL':'gpu_evidence_urls','软件版本/实现说明':'software_metadata_notes','其他官方文档':'additional_docs_urls'}

def workbook_rows(path):
    """The method-ID join is explicit; other sheets cannot overwrite method records."""
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(path) as z:
        require(sum(i.file_size for i in z.infolist())<=100_000_000,'E_KNOWLEDGE_BUDGET','Expanded workbook exceeds 100 MB')
        def xml(name):
            raw=z.read(name);require(b'<!DOCTYPE' not in raw.upper(),'E_KNOWLEDGE','DTD not allowed');return ET.fromstring(raw)
        strings=[''.join(t.text or '' for t in x.iter('{'+ns['s']+'}t')) for x in xml('xl/sharedStrings.xml')] if 'xl/sharedStrings.xml' in z.namelist() else []
        merged={};found=set()
        for name in sorted(z.namelist()):
            if not re.fullmatch(r'xl/worksheets/sheet\d+\.xml',name):continue
            rows=xml(name).findall('s:sheetData/s:row',ns)
            parsed=[];unsupported_formula=False
            for row in rows:
                cells={}
                for cell in row:
                    col=re.match('[A-Z]+',cell.attrib['r']).group();value=cell.find('s:v',ns)
                    formula=cell.find('s:f',ns)
                    value=strings[int(value.text)] if cell.attrib.get('t')=='s' and value is not None else ''.join(t.text or '' for t in cell.iter('{'+ns['s']+'}t')) or (value.text if value is not None else '')
                    if formula is not None:
                        literal=re.fullmatch(r'=?HYPERLINK\("([^"]+)",\s*"[^"]*"\)',formula.text or '',re.I)
                        if literal:value=literal[1]
                        else:unsupported_formula=True
                    cells[col]=value
                parsed.append(cells)
            if not parsed:continue
            header=parsed[0]
            if not {'方法ID','方法/系列'}<=set(header.values()):continue
            if not ({'主类别','主要用途'}<=set(header.values()) or {'输入数据语义','别名'}<=set(header.values())):continue
            require(not unsupported_formula,'E_KNOWLEDGE','Knowledge tables accept literal values and literal HYPERLINK URLs only; formulas are not evaluated')
            found.add('main' if '主要用途' in header.values() else 'metadata');seen=set()
            for cells in parsed[1:]:
                row={HEADERS[h]:cells.get(c,'') for c,h in header.items() if h in HEADERS}
                mid=row.get('method_id');require(mid and re.fullmatch(r'M-[A-Za-z0-9_-]{1,80}',mid) and mid not in seen,'E_KNOWLEDGE','Missing, unsafe or duplicate method ID in a knowledge sheet');seen.add(mid)
                merged.setdefault(mid,{}).update({k:v for k,v in row.items() if v!=''})
        require(found=={'main','metadata'},'E_KNOWLEDGE','Expected 方法目录 and 方法元信息 tables joined by 方法ID')
    rows=list(merged.values())
    domains={'scRNA':'scrna','scRNA/snRNA':'scrna','scATAC':'scatac','空间RNA/ATAC':'spatial','空间组学':'spatial','空间组':'spatial','scMultiome':'rna_atac','scMultiome(RNA+ATAC)':'rna_atac','RNA+ATAC':'rna_atac','bulkRNA':'bulk_rna','bulkATAC':'bulk_atac'}
    gpu={'需要GPU':'required','必需':'required','必需（限定官方流程）':'required','无需GPU':'not_required','无需':'not_required','无需（官方CPU流程）':'not_required','可选GPU':'optional','可选':'optional','可选（CPU可运行）':'optional','依实现而定':'implementation_dependent','依实现':'implementation_dependent','依实现/用法':'implementation_dependent','未确认':'not_confirmed'}
    for row in rows:
        for key in ('aliases','domains','gpu_evidence_urls','additional_docs_urls','secondary_tasks'):
            row[key]=[s.strip() for s in re.split('[;；\n]',str(row.get(key,''))) if s.strip()]
        row['domains']=[domains.get(s,s) for s in row['domains']]
        require(set(row['domains'])<={'scrna','scatac','spatial','rna_atac','bulk_rna','bulk_atac'},'E_KNOWLEDGE','Unrecognised domain label in workbook')
        row['gpu_requirement']=gpu.get(row.get('gpu_requirement'),'not_confirmed')
        for key in ('code_url','official_docs_url','version_source'):
            if row.get(key) in ('未确认','未找到','不适用'):row[key]=None
        if row.get('latest_version') in ('未确认','未查到稳定版本','未明确发布版本'):row['latest_version']=None
        for key in ('software_checked_on','citation_retrieved_on'):
            value=row.get(key,'')
            if re.fullmatch(r'\d{5}(?:\.0)?',value):row[key]=(datetime(1899,12,30)+timedelta(days=float(value))).date().isoformat()
        for key in ('publication_year','citation_count'):
            if str(row.get(key,'')).isdigit():row[key]=int(row[key])
    return rows

def load_rows(path):
    path=Path(path)
    if path.suffix.lower()=='.xlsx':return workbook_rows(path)
    data=json.loads(path.read_text(encoding='utf8'))
    return data['methods'] if isinstance(data,dict) else data

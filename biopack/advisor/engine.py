"""Reproducible retrieval and conservative scientific gates, independent of the LLM."""
import re
from urllib.parse import urlsplit
from biopack.advisor.knowledge import knowledge, tokens, CATEGORY_TERMS, DOMAINS
from biopack.advisor.schemas import Profile

def infer_local(text, previous):
    p=Profile.model_validate(previous).model_dump();s=text.lower().replace('－','-')
    domains=[]
    for domain,patterns in {
        'bulk_rna':[r'bulk\s*rna'], 'bulk_atac':[r'bulk\s*atac'],
        'scrna':[r's[cn]\s*rna',r'单[细胞核]+\s*rna',r'单细胞转录'],
        'scatac':[r'sc\s*atac',r'单[细胞核]+\s*atac',r'单细胞染色质'],
        'spatial':[r'空间',r'spatial',r'visium',r'merfish'],
        'rna_atac':[r'multiome',r'多组学',r'rna\s*[+&/]\s*atac',r'rna与atac'],
    }.items():
        if any(re.search(x,s) for x in patterns):domains.append(domain)
    if domains:p['domains']=domains
    cats=[k for k,words in CATEGORY_TERMS.items() if any(w in s for w in words)]
    if '空间定位/去卷积' in cats:cats=[c for c in cats if c!='细胞组成与反卷积']
    if '空间邻域/通讯' in cats:cats=[c for c in cats if c!='细胞通讯']
    if cats:p['categories']=cats[:5]
    if not p['goal'] or cats:p['goal']=text[:2000]
    formats=[f for f in ['h5ad','h5mu','fragments','bam','fastq'] if f in s]
    if formats:p['formats']=formats
    # Only explicit scale declarations; numerical integer values never prove counts.
    if re.search(r'gene.?activity|基因活性',s):p['representation']='gene_activity'
    elif re.search(r'预测表达|predicted rna',s):p['representation']='predicted'
    elif re.search(r'log1p|log表达|对数表达',s):p['representation']='log1p'
    elif re.search(r'归一化(?:表达|矩阵)|normalized',s):p['representation']='normalized'
    elif re.search(r'原始(?:表达)?(?:整数)?计数|原始\s*(?:整数)?\s*counts|\braw(?:\s+(?:umi|read|integer))?[\s_-]*counts\b',s):p['representation']='raw_counts'
    elif re.search(r'估计计数|estimated.?counts',s):p['representation']='estimated_counts'
    if re.search(r'没有gpu|无gpu|不能用gpu|只有cpu|cpu.?only|仅cpu|linux\s*cpu',s):p['device']='cpu'
    elif re.search(r'有gpu|使用gpu|有.*nvidia|有.*cuda',s):p['device']='gpu'
    if '不要求离线' in s:p['offline']='no'
    elif any(x in s for x in ['不能联网','断网','离线','offline']):p['offline']='yes'
    elif any(x in s for x in ['可以联网','允许联网']):p['offline']='no'
    if any(x in s for x in ['部分配对','partially paired']):p['pairing']='partial'
    elif any(x in s for x in ['非配对','不配对','未配对','unpaired']):p['pairing']='unpaired'
    elif any(x in s for x in ['已配对','配对数据','paired']):p['pairing']='paired'
    if re.search(r'无生物(?:学)?重复|没有生物(?:学)?重复|每组[只仅]?一[个例]样本|每组1[个例]样本|no biological replicates',s):p['biological_replicates']='no'
    elif re.search(r'[有个]生物(?:学)?重复|[2-9二三四五六七八九][个位例]?(?:独立)?(?:生物(?:学)?重复|供体|生物样本)',s):p['biological_replicates']='yes'
    if re.search(r'无(?:标注)?参考|没有(?:标注)?参考|没有参考标签',s):p['reference_labels']='no'
    elif re.search(r'有(?:标注)?参考|参考标签齐全',s):p['reference_labels']='yes'
    if re.search(r'没有空间坐标|无空间坐标',s):p['spatial_coordinates']='no'
    elif re.search(r'有空间坐标|含空间坐标|坐标齐全',s):p['spatial_coordinates']='yes'
    if re.search(r'条件差异|处理组|对照组|病例|疾病.*对照',s):p['comparison']='condition'
    elif re.search(r'找marker|聚类标记|群体标记',s):p['comparison']='marker'
    if re.search(r'只(?:用|要)\s*r(?:语言|包|\b)|偏好\s*r\b',s):p['platform']='R'
    elif re.search(r'只(?:用|要)python|偏好python',s):p['platform']='Python'
    if re.search(r'人类|人源|物种是人|\bhuman\b|homo sapiens',s):p['species']='Homo sapiens'
    elif re.search(r'小鼠|\bmouse\b|mus musculus',s):p['species']='Mus musculus'
    return p

def scope_conflict(text):
    s=text.lower()
    return bool(re.search(r'宏基因组|metagenom|蛋白质组|proteomics|代谢组|metabolom|\bgwas\b|dna变异',s)) and not bool(re.search(r'rna|atac|空间|spatial',s))

def questions(p):
    q=[]
    if not p['domains']:q.append('数据属于 scRNA、scATAC、空间组、RNA+ATAC、bulk RNA 还是 bulk ATAC？h5ad 只是格式。')
    if not p['categories']:q.append('你希望得到什么结果，例如细胞注释、差异表达、空间定位或调控网络？')
    if p['representation']=='unknown' and not set(p['formats'])&{'fastq','bam','fragments'}:q.append('要使用的是原始 counts、归一化/log 表达，还是其他表示？它位于 X 还是某个 layer？')
    if '差异表达/可及性' in p['categories']:
        if p['comparison']=='unknown' and not set(p['domains'])&{'bulk_rna','bulk_atac'}:q.append('是找细胞群 marker，还是比较处理条件？条件差异需要生物学重复及样本设计。')
        if p['biological_replicates']=='unknown':q.append('每个条件有多少独立供体/生物样本？同一供体的细胞不算独立重复。')
    if 'rna_atac' in p['domains'] and p['pairing']=='unknown':q.append('RNA 与 ATAC 是实测配对、非配对还是部分配对？是否有显式细胞与样本映射？')
    if '注释/标签转移' in p['categories'] and p['reference_labels']=='unknown':q.append('是否有带标签的参考数据？如果没有，可以比较预训练模型或标记基因方法及其物种覆盖。')
    if 'spatial' in p['domains'] and p['spatial_coordinates']=='unknown':q.append('空间数据是否含坐标？是 spot 还是细胞分辨率，是否另有单细胞参考？')
    return q[:3]

COUNT_METHODS={'DESeq','DESeq2','edgeR','PyDESeq2','DEGseq','baySeq','EBSeq','ComBat-seq','sctransform','SCTransform','scVI','scANVI','PeakVI','MultiVI'}

def assess(m,p):
    blocked=[];missing=[];caveats=[]
    text=' '.join(str(m.get(k) or '') for k in ['input_data','pairing','assets']).lower()
    if p['device']=='cpu':
        if m['gpu_requirement']=='required':blocked.append('当前官方用法要求GPU，与你的CPU条件冲突。')
        elif m['gpu_requirement'] in ('not_confirmed','implementation_dependent'):missing.append('需要核实所选用法的CPU路径；目录没有足够证据保证CPU可运行。')
    requires_counts=m['method_name'] in COUNT_METHODS or bool(re.search(r'原始.*计数|原始.*counts|raw counts',str(m.get('input_data','')).lower()))
    if requires_counts and p['representation'] in {'normalized','log1p','residuals','embedding','gene_activity','predicted'}:
        blocked.append('该方法的已记录输入要求原始计数；当前表示不能通过改名或反向变换冒充counts。')
    if requires_counts and p['representation']=='estimated_counts':missing.append('估计计数与原始整数counts不同，需核实该实现接受的估计量和导入方案。')
    if requires_counts and p['representation']=='unknown':missing.append('需确认原始counts所在层及其来源。')
    if p['representation'] in {'gene_activity','predicted'} and set(p['domains'])&{'scrna','bulk_rna'}:blocked.append('当前是ATAC代理值或预测RNA，不能当作实测RNA使用。')
    if m['category']=='差异表达/可及性' and (p['comparison']=='condition' or set(p['domains'])&{'bulk_rna','bulk_atac'}):
        if p['biological_replicates']=='no':blocked.append('缺少独立生物学重复，不能将细胞或技术重复当作样本开展常规条件效应推断。')
        elif p['biological_replicates']=='unknown':missing.append('需要生物样本、条件、受试者关系和contrast设计。')
        if set(p['domains'])&{'scrna','scatac'}:caveats.append('条件差异优先核对按供体与细胞群聚合的pseudobulk，或显式重复测量模型。')
    pair=str(m.get('pairing') or '').lower()
    paired_only=pair in {'paired','paired_spatial_modalities','required','requires_paired','配对','实测配对'} or ('仅配对' in pair)
    needs_pairing=paired_only or pair in {'paired/partially_paired','partially_paired'}
    if needs_pairing and p['pairing']=='unpaired':blocked.append('该用法要求至少部分配对观测；不能按行号或相同barcode字符串补造配对。')
    elif needs_pairing and p['pairing']=='unknown':missing.append('需要显式配对映射与样本身份检查。')
    elif paired_only and p['pairing']=='partial':missing.append('该用法要求完整配对，需确认可用的配对子集及剔除缺失模态的影响。')
    if 'spatial' in m['domains'] and 'spatial' in p['domains']:
        needs_coordinates=bool(re.search(r'坐标|coordinates|spatial positions',str(m.get('input_data') or ''),re.I))
        if p['spatial_coordinates']=='no' and needs_coordinates:blocked.append('该方法的已记录输入包含空间坐标；当前缺少位置/邻域信息，不能从普通表达矩阵补造。')
        elif p['spatial_coordinates']=='unknown':missing.append('需核对空间坐标、分辨率和参考数据前提。')
    if m['category']=='注释/标签转移' and re.search(r'参考.*标签|有标签.*参考|labeled reference',text) and not re.search('模型|model|marker|标记',text):
        if p['reference_labels']=='no':blocked.append('该参考转移用法需要有标签参考，你声明目前没有。')
        elif p['reference_labels']=='unknown':missing.append('需要有标签的参考集与共同基因空间。')
    if m.get('assets'):missing.append('外部资产需准备并核实：'+str(m['assets'])[:240])
    if p['offline']=='yes':caveats.append('离线镜像、运行时联网行为和资产完整性尚需封装验证；文献记录不等于离线可运行。')
    if p['platform']!='any' and p['platform'].lower() not in str(m.get('platform') or '').lower():caveats.append('当前记录的平台不符合你的偏好，保留作为方法备选。')
    if not p['species']:missing.append('需核对物种、基因ID/参考组装及模型覆盖。')
    return {'status':'incompatible' if blocked else 'needs_information' if missing else 'candidate','blocking_reasons':blocked,'requirements':list(dict.fromkeys(missing)),'caveats':caveats}

def repo_key(url):
    try:
        parsed=urlsplit(url or '')
        if parsed.hostname not in ('github.com','www.github.com'):return None
        parts=parsed.path.strip('/').split('/')
        return '/'.join(parts[:2]).removesuffix('.git').lower() if len(parts)>=2 else None
    except ValueError:return None

def recommend(profile,query,installed=None,limit=6,index_root=None):
    p=Profile.model_validate(profile).model_dump();query_tokens=tokens(query+' '+p['goal']);ranked=[]
    if not p['domains'] and not p['categories']:return {'recommendations':[],'excluded':[],'questions':questions(p)}
    from biopack.advisor.vector_index import MethodIndex
    retrieved=MethodIndex(index_root).search(query+' '+p['goal'],p['domains'],100)
    vectors={r['method_id']:r for r in retrieved['results']}
    for m in knowledge()['methods']:
        if p['domains'] and not set(m['domains'])&set(p['domains']):continue
        name_hit=any(re.search(r'(?<![a-z0-9])'+re.escape(n.lower())+r'(?![a-z0-9])',(query+' '+p['goal']).lower()) for n in [m['method_name']]+(m.get('aliases') or []) if len(n)>2)
        if p['categories'] and m['category'] not in p['categories'] and not name_hit:continue
        blob=' '.join(str(m.get(k) or '') for k in ('method_name','aliases','main_use','input_data','output_data','secondary_tasks'))
        score=20*name_hit+8*(m['category'] in p['categories'])+min(12,len(query_tokens&tokens(blob)))
        score+=12*vectors.get(m['method_id'],{}).get('vector_score',0)
        if p['platform']!='any' and p['platform'].lower() in str(m.get('platform') or '').lower():score+=2
        if p['device']=='cpu' and m['gpu_requirement'] in {'optional','not_required'}:score+=2
        assessment=assess(m,p)
        candidate={k:m.get(k) for k in ('method_id','method_name','category','domains','main_use','input_data','output_data','pairing','assets','paper_title','publication_year','journal','paper_url','primary_doi','code_url','official_docs_url','platform','gpu_requirement','gpu_notes','gpu_evidence_urls','latest_version','version_component','version_kind','version_source','software_checked_on')}
        candidate.update(assessment=assessment,reason=m['main_use'],retrieval_score=score,
                         evidence_status='literature_and_documentation_only',availability={'status':'not_matched_in_library','methods':[], 'scope':'本机工作台bundle；没有匹配不代表其他注册表或外部环境不存在该方法。'})
        candidate.update(dependencies=vectors.get(m['method_id'],{}).get('dependencies',[]),
                         dependency_status=vectors.get(m['method_id'],{}).get('dependency_status','not_collected'),
                         index_fingerprint=retrieved['index']['fingerprint'])
        key=repo_key(m['code_url'])
        for entry in installed or []:
            if key and repo_key(entry.get('identity'))==key:
                candidate['availability']['status']='matching_source_in_library'
                candidate['availability']['methods'].append({'method_id':entry['method_id'],'name':entry.get('default_title'),'contracts':[c['contract_id'] for c in entry.get('capabilities',[])],'notice':'同来源的部分用法已入库；仍需在“我的数据”核对具体接口及输入。'})
        ranked.append(candidate)
    ranked.sort(key=lambda r:(-r['retrieval_score'],r['method_name'].lower()))
    good=[r for r in ranked if r['assessment']['status']!='incompatible'][:limit]
    bad=[r for r in ranked if r['assessment']['status']=='incompatible'][:4]
    return {'recommendations':good,'excluded':bad,'questions':questions(p),'index':retrieved['index'],'ranking_policy':'本地向量与名称检索，结合分析目标、数据场景和科学前提筛选；引用数与期刊不参与适用性评分。'}

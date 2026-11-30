import json
import re
from functools import lru_cache
from pathlib import Path

DOMAINS={'scrna':'scRNA / snRNA','scatac':'scATAC','spatial':'空间 RNA / ATAC','rna_atac':'scMultiome RNA+ATAC','bulk_rna':'bulk RNA','bulk_atac':'bulk ATAC'}
CATEGORY_TERMS={
 'CNV/恶性细胞推断':['cnv','恶性','肿瘤细胞','拷贝数'],
 'motif/TF活性与足迹':['motif','足迹','footprint','tf活性'],
 'peak–gene关联':['peak-gene','peak gene','峰基因','peak–gene'],
 '分割/分子分配':['分割','segmentation','分子分配'],
 '分析平台与工作流':['完整流程','全流程','从头分析','工具箱','pipeline'],
 '剪接与异构体/APA':['剪接','splicing','异构体','isoform','apa'],
 '功能富集与通路评分':['富集','enrichment','通路','基因集','gsea'],
 '区域注释与富集':['区域注释','峰注释','区域富集'],
 '去污染与双细胞':['双细胞','doublet','污染','ambient'],
 '图像与表达联合':['组织图像','图像预测','histology'],
 '峰识别与区域处理':['peak calling','call peak','峰识别','共同peak','区域计数'],
 '差异表达/可及性':['差异表达','差异可及性','differential expression','differential accessibility','差异基因','marker','标记基因'],
 '归一化与特征选择':['归一化','高变基因','hvg','normalize','特征选择'],
 '性状/疾病关联':['性状','疾病关联'], '扰动响应预测':['扰动','perturbation'],
 '批次整合与变异分析':['批次','batch','同模态整合','数据整合'],
 '样本拆分/基因型拆样':['拆样','demultiplex'],
 '比对与定量':['比对','定量','alignment','quantification'],
 '注释/标签转移':['细胞注释','细胞类型','细胞标签','cell type','annotation','标签转移'],
 '空间域/变异基因':['空间域','空间聚类','空间变异','spatial domain','svg'],
 '空间增强/插补':['空间增强','空间插补','超分辨'],
 '空间定位/去卷积':['空间映射','空间定位','空间去卷积','tangram','spot组成','spot 组成','细胞定位'],
 '空间邻域/通讯':['空间通讯','空间邻域','niche','生态位'],
 '空间配准/重建':['配准','切片对齐','空间重建'],
 '细胞/样本质控':['质控','qc','质量控制'],
 '细胞基础模型':['基础模型','foundation','预训练'],
 '细胞组成与反卷积':['反卷积','去卷积','deconvolution','细胞比例','组成差异'],
 '细胞通讯':['细胞通讯','配体','受体','communication'],
 '表达去噪/插补':['去噪','表达插补','imputation'],
 '读段质控与预处理':['接头','读段质控','trim','fastq质控'],
 '调控网络/调控子':['调控网络','grn','regulon','调控子','irena'],
 '跨模态整合/匹配/预测':['跨模态','联合表征','multiome整合','rna+atac整合','模态预测'],
 '轨迹/velocity':['轨迹','伪时间','velocity','发育','pseudotime'],
 '降维/聚类':['降维','聚类','clustering','embedding','umap'],
}

@lru_cache(maxsize=1)
def knowledge():
    result=json.loads((Path(__file__).parent/'data/catalog.json').read_text(encoding='utf8'))
    assert len({m['method_id'] for m in result['methods']})==len(result['methods'])
    return result

def metadata():
    k=knowledge()
    return {key:k[key] for key in ('version','as_of','source','source_sha256','notice')}|{'method_count':len(k['methods']),'domains':DOMAINS,'categories':sorted({r['category'] for r in k['methods']})}

def tokens(text):
    s=text.lower();words=set(re.findall(r'[a-z][a-z0-9+_-]{1,}',s))
    for part in re.findall(r'[\u4e00-\u9fff]+',s):words.update(part[i:i+2] for i in range(len(part)-1))
    return words

def find_method(mid):
    return next((m for m in knowledge()['methods'] if m['method_id']==mid),None)

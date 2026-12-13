from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Domain=Literal['scrna','scatac','spatial','rna_atac','bulk_rna','bulk_atac']
Answer=Literal['yes','no','unknown']
class Profile(BaseModel):
    model_config=ConfigDict(extra='forbid')
    domains:list[Domain]=Field(default_factory=list,max_length=6)
    categories:list[str]=Field(default_factory=list,max_length=5)
    goal:str=Field(default='',max_length=2000)
    representation:Literal['raw_counts','estimated_counts','normalized','log1p','residuals','embedding','gene_activity','predicted','unknown']='unknown'
    formats:list[Literal['h5ad','h5mu','matrix','fragments','bam','fastq']]=Field(default_factory=list,max_length=6)
    species:str=Field(default='',max_length=120)
    pairing:Literal['paired','unpaired','partial','unknown']='unknown'
    biological_replicates:Answer='unknown'
    reference_labels:Answer='unknown'
    spatial_coordinates:Answer='unknown'
    comparison:Literal['condition','marker','unknown']='unknown'
    device:Literal['cpu','gpu','unknown']='unknown'
    offline:Answer='unknown'
    platform:Literal['any','R','Python','CLI']='any'

class MessageInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    message:str=Field(min_length=1,max_length=6000)
    mode:Literal['llm','local']='llm'
    locale:Literal['en','zh-CN']='zh-CN'
    profile:dict=Field(default_factory=dict,max_length=16)
    upload_ids:list[str]=Field(default_factory=list,max_length=3)
    request_id:str=Field(pattern=r'^[0-9a-f]{32}$')

class ConversationInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    title:str=Field(default='数据与方法咨询',max_length=100)

def strict(schema):
    """All model output keys are explicit, including unknown values."""
    if isinstance(schema,dict):
        schema={k:strict(v) for k,v in schema.items() if k!='default'}
        if schema.get('type')=='object':schema.update(required=list(schema.get('properties',{})),additionalProperties=False)
    elif isinstance(schema,list):schema=[strict(x) for x in schema]
    return schema

def interpretation_schema():
    p=strict(Profile.model_json_schema())
    return {'type':'object','properties':{'profile':p,'summary':{'type':'string','maxLength':1800}},'required':['profile','summary'],'additionalProperties':False}

def explanation_schema(ids):
    item={'type':'object','properties':{'method_id':{'type':'string','enum':ids},'reason':{'type':'string','maxLength':700}},'required':['method_id','reason'],'additionalProperties':False}
    return {'type':'object','properties':{'summary':{'type':'string','maxLength':2000},'recommendations':{'type':'array','items':item,'maxItems':6}},'required':['summary','recommendations'],'additionalProperties':False}

def obj(props):
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}

S={'type':'string'}
def array(value): return {'type':'array','items':value}
EVIDENCE=obj({'source_id':S,'file':S,'quote':S,'supports':S})
ASSET=obj({'asset_id':S,'url':S,'sha256':S,'filename':S,'license':S,'compatibility':S})
CAPABILITY=obj({'capability_id':S,'source_ids':array(S),'name':S,'entrypoint':S,'contract_id':{'type':['string','null']},'status':{'enum':['matched','out_of_scope','unknown_task','ambiguous_profile','unsupported_task','incompatible_profile','missing_assets','needs_contract_extension']},'rationale':S,'evidence':array(EVIDENCE),'required_assets':array(ASSET),'conflicts':array(S),'preprocessing':array(S),'environment':obj({'python':S,'pip':array(S),'apt':array(S),'r_packages':array(S),'system_notes':S,'requires_gpu':{'type':'boolean'}})})
USAGE=obj({'usage_id':S,'source_ids':array(S),'name':S,'goal':S,'input_summary':S,'output_summary':S,'capability_ids':array(S),'modes':array(S),'steps':array(S),'evidence':array(EVIDENCE)})
DISCOVERY=obj({'capabilities':array(CAPABILITY),'usages':array(USAGE),'relationships':array(obj({'from':S,'to':S,'relation':{'enum':['same_implementation','uses','reimplementation','independent','uncertain']},'evidence':array(EVIDENCE)})),'workflow_links':array(obj({'from':S,'to':S,'relation':{'enum':['depends_on']},'evidence':array(EVIDENCE)})),'warnings':array(S)})
GENERATION=obj({'adapter_python':S,'supporting_files':array(obj({'path':S,'content':S})),'pip_requirements':array(S),'apt_packages':array(S),'install_commands':array(array(S)),'notes':array(S),'algorithm_modified':{'type':'boolean'}})

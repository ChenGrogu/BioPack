from biopack.web.method_library import merged_usages


def test_manual_override_keeps_new_deliveries_and_merges_usage_versions():
    manuals=[{'usages':[{'usage_id':'prepare','name':'Preferred title','capability_ids':['old-qc']}],
              'capabilities':[]},
             {'usages':[{'usage_id':'prepare','name':'New version','capability_ids':['new-qc']}],
              'capabilities':[]}]
    rows=merged_usages(manuals,[{'tool_id':k} for k in ('old-qc','new-qc','new-normalization')])
    assert rows[0]['name']=='Preferred title'
    assert set(rows[0]['capability_ids'])=={'new-qc','old-qc'}
    assert rows[1]['capability_ids']==['new-normalization']
    assert manuals[0]['usages'][0]['capability_ids']==['old-qc']


def test_standard_tool_mapping_does_not_create_duplicate_tag():
    manuals=[{'usages':[{'usage_id':'prepare','capability_ids':['declared']}],
              'capabilities':[{'capability_id':'declared','standard_tool_id':'delivered'}]}]
    assert len(merged_usages(manuals,[{'tool_id':'delivered'}]))==1

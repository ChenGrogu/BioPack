def test_snapshot_null_environment_keeps_distinct_software(tmp_path):
    from biopack.market.cli import status
    common={'status':'installation_checked','scientific_analysis':'not_run','gpu_execution':'not_run'}
    rows=[{**common,'software_id':'a','environment_id':None,'started':1},
          {**common,'software_id':'b','environment_id':None,'started':2},
          {**common,'software_id':'a','environment_id':'a--cuda','started':3}]
    plan={'catalogue_records':2,'software':[{'software_id':'a'},{'software_id':'b'}],'unresolved':[]}
    result=status(tmp_path,plan_record=plan,attempt_records=rows)
    assert result['environment_variants']==3
    assert result['unique_software_attempted']==2
    assert result['current_software_status']=={'installation_checked':3}
    assert result['not_attempted_software']==0

"""Conservative cross-repository candidates; construction and execution decide success."""
import hashlib
import json
import re
from packaging.requirements import Requirement
from biopack.common import require
from biopack.packaging.r_versions import r_version_parts


def constraints(cap):
    env=cap['environment'];result={}
    for field in ('pip','apt','r_packages'):
        for raw in env.get(field,[]):
            if field=='pip':
                try:
                    req=Requirement(raw);name=re.sub(r'[-_.]+','-',req.name).lower();value=str(req)
                except ValueError:return None
            else:
                name=re.split(r'[=<>!\s(]',raw,1)[0].lower();value=raw
            key=(field,name)
            if key in result and result[key]!=value:return None
            result[key]=value
    return result


def compatible(left,right):
    if left.get('native_python_binding') or right.get('native_python_binding'):return False
    if left['contract_id']!=right['contract_id']:return False
    for field in ('python','requires_gpu'):
        if left['environment'].get(field)!=right['environment'].get(field):return False
    if left.get('python_environment','inherited')!=right.get('python_environment','inherited'):return False
    a,b=constraints(left),constraints(right)
    return a is not None and b is not None and all(a[k]==b[k] for k in a.keys()&b.keys())


def candidates(capabilities):
    groups=[]
    for cap in capabilities:
        if cap.get('status')!='matched' or not cap.get('execution_plan') or constraints(cap) is None:continue
        for group in groups:
            if all(compatible(cap,other) for other in group):group.append(cap);break
        else:groups.append([cap])
    result=[]
    for group in groups:
        if len(group)<2:continue
        identity=[{k:c.get(k) for k in ('capability_id','source_ids','environment','contract_id','python_environment')} for c in group]
        key='benchmark-'+hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:16]
        result.append((key,group))
    return result


def check_installed(capabilities,generations,inventory):
    """Check R/system requirements in the effective final library, after sharing.

    Python pins are checked by the shared builder's existing version receipt.
    Bare R names require presence; version constraints retain R numeric semantics.
    Unknown constraint syntax requires isolation rather than a compatibility claim.
    """
    import operator
    operators={'==':operator.eq,'>=':operator.ge,'<=':operator.le,'>':operator.gt,'<':operator.lt,'!=':operator.ne}
    records=[]
    for cap in capabilities:
        checked=[]
        for raw in cap['environment'].get('r_packages',[]):
            match=re.fullmatch(r'\s*([A-Za-z][A-Za-z0-9.]*)\s*(?:\(?\s*(==|>=|<=|!=|>|<)\s*([0-9]+(?:[.-][0-9]+)+)\s*\)?)?\s*',raw)
            require(match is not None,'E_SHARED_CONFLICT','Unresolved R dependency requirement: '+raw)
            actual=inventory.get('r_packages',{}).get(match[1]);require(actual is not None,'E_SHARED_CONFLICT','R package missing from effective library: '+match[1])
            if match[2]:
                a,b=r_version_parts(actual),r_version_parts(match[3]);require(a and b,'E_SHARED_CONFLICT','Unrecognized R version for '+match[1])
                length=max(len(a),len(b));a=a+(0,)*(length-len(a));b=b+(0,)*(length-len(b))
                require(operators[match[2]](a,b),'E_SHARED_CONFLICT',f'R version conflict after sharing: {raw}, installed {actual}')
            checked.append({'kind':'R','requirement':raw,'installed':actual})
        for raw in generations[cap['capability_id']]['apt_packages']:
            name,_,version=raw.partition('=');packages=inventory.get('system_packages',{});actual=packages.get(name) or packages.get(name+':amd64')
            require(actual and (not version or actual==version),'E_SHARED_CONFLICT','System package mismatch after sharing: '+raw)
            checked.append({'kind':'system','requirement':raw,'installed':actual})
        records.append({'capability_id':cap['capability_id'],'status':'passed','checks':checked})
    return {'status':'passed','image_id':inventory['image_id'],'methods':records,'scope':'Effective R library and system package requirements; Python pins and analysis execution checked separately'}

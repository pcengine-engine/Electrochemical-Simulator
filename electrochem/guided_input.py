"""Guided editing of existing normalized formal CV records; no inferred evidence."""
import json, math, hashlib
FIELDS={'temperature':'Temperature','area':'Electrode area','length':'Diffusion domain length','start':'Start potential','vertex':'Reversal potential','end':'End potential','scan_rate':'Scan rate','time_step':'Time step'}
def fields(raw):
    q=json.loads(raw)
    return {k:(q[k]['quantity']['value'],q[k]['quantity']['units']) for k in FIELDS}
def edit(raw, changes):
    q=json.loads(raw)
    for k,v in changes.items():
        if k not in FIELDS or type(v) not in (int,float) or not math.isfinite(v): raise ValueError('Invalid guided field')
        if v==q[k]['quantity']['value']: continue
        # Changed values cannot inherit the reference's evidence or uncertainty.
        p=q[k]; p['quantity']['value']=v; p['evidence']='unresolved'; p['source']=None; p['applicability']='unknown'; p['uncertainty']=None
    return json.dumps(q,sort_keys=True,allow_nan=False)
def review_key(raw,fmt):
    return hashlib.sha256(json.dumps([raw,fmt],ensure_ascii=False).encode()).hexdigest()
def eligible(q,ref):
    return bool(q.get('proposal') and q.get('normalized_request_json') and q.get('configuration_sha256')==ref.get('configuration_sha256') and q.get('normalized_request_json')==ref.get('raw') and not any(q.get(k) for k in ('errors','missing','unresolved')) and q.get('predictive_authorized') is False)
def evidence_rows(raw):
    rows=[]
    def walk(v,path):
        if isinstance(v,dict):
            if 'quantity' in v and 'evidence' in v:
                q=v['quantity']; s=v.get('source') or {}; rows.append(dict(path=path,value=q.get('value'),units=q.get('units'),basis=q.get('basis'),evidence=v['evidence'],source=s.get('source_id'),uncertainty=json.dumps(v.get('uncertainty'))))
            for k,x in v.items(): walk(x,path+'/'+k)
        elif isinstance(v,list):
            for i,x in enumerate(v): walk(x,path+'/'+str(i))
    walk(json.loads(raw),''); return rows

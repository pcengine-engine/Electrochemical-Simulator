"""Explicit inventory of legacy configuration leaves; not a solver input."""
from .adapters import adapt_config
NUMERICAL={'grid_points':120,'time_step_s':.05,'mesh_kind':'uniform','electrode_boundary':'cell_center','potential_root_tolerance_V':1e-13,'potential_root_rtol':8.881784197001252e-16,'positivity_tolerance_mol_m3':None}
CONTEXT={'/name','/electrode/material','/cv/reference_electrode','/electrolyte/conductivity_provenance'}
def audit(config):
    req=adapt_config(config); bundle=req.parameters.validated_snapshot(); rows={}
    for p in bundle.parameters:
        rows[p.configuration_path]={'classification':'physical','usage':p.usage,'origin':p.origin,'parameter':p.name,'value':p.quantity.value if p.quantity else p.categorical_value,'dependencies':p.dependency_roles}
    phase=config.get('transport',{}).get('mode')=='phase_resolved'
    for k,d in NUMERICAL.items():
        v=config.get('numerics',{}); rows['/numerics/'+k]={'classification':'numerical','usage':'computational' if k in ('grid_points','time_step_s') or phase else 'validation_only' if k!='positivity_tolerance_mol_m3' else 'inactive','origin':'supplied' if k in v else 'defaulted','value':v.get(k,d)}
    def walk(v,path=''):
        if isinstance(v,dict):
            for k,x in v.items():walk(x,path+'/'+str(k).replace('~','~0').replace('/','~1'))
        elif isinstance(v,list):
            for i,x in enumerate(v):walk(x,path+'/'+str(i))
        elif path not in rows:
            context=path in CONTEXT or path.startswith('/parameter_provenance/') or path.endswith('/chemical_id')
            inactive=path=='/numerics/nonlinear_tolerance' or (not phase and path.startswith(('/transport/environments/','/transport/exchange/'))) or (config['electrolyte']['type']=='conventional' and path.startswith('/electrolyte/components/')) or (config['electrolyte'].get('conductivity_model',{}).get('mode','measured')!='nernst_einstein' and path.startswith('/electrolyte/conductivity_model/ions/'))
            rows[path]={'classification':'context' if context else 'physical' if inactive else 'unclassified','usage':'contextual' if context else 'inactive' if inactive else 'unknown','origin':'supplied','value':v}
    walk(config);return rows

def migrate_legacy_request(payload):
    """Rebuild audit metadata from original config, never promote old evidence."""
    if payload.get('schema_version')!='1.0':raise ValueError('expected revision 1.0 legacy request')
    return adapt_config(payload['legacy_config'])

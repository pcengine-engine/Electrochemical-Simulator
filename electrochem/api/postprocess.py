"""Read-only postprocessing of verified stored arrays; no solver invocation."""
import numpy as np
from fastapi import HTTPException
from .binary_results import create_app as binary_app
from .service import FLAGS


def create_app(path):
    app=binary_app(path)
    # Reuse existing integrity-checked readers, under one store lock for snapshot consistency.
    routes={r.path:r.endpoint for r in app.routes if hasattr(r,'endpoint')}
    manifest=routes['/v1/jobs/{key}/solutions/{role}']
    array=routes['/v1/jobs/{key}/solutions/{role}/arrays/{name}']
    summary=routes['/v1/jobs/{key}/result']

    @app.get('/v1/jobs/{key}/postprocess/{role}/{view}')
    def plot(key:str,role:str,view:str,start:int=0,count:int=100,species:str|None=None):
        if view not in ('cv','peaks','profile','contour','flux','conservation','convergence','surface','inventory'):
            raise HTTPException(404,'unknown view')
        if start<0 or not 1<=count<=100:raise HTTPException(422,'invalid slice')
        # Existing readers acquire the same lock; Store uses RLock.
        with app.state.store.lock:
            m=manifest(key,role); ids=m['metadata']['species_ids']; n=m['arrays']['time_s']['shape'][0]
            if species is not None and species not in ids:raise HTTPException(422,'unknown species')
            if view in ('profile','contour') and species is None:raise HTTPException(422,'species required')
            if start>=n:raise HTTPException(416,'outside time axis')
            def read(name,s=start,c=count):return array(key,role,name,s,c)['values']
            def full(name):
                size=m['arrays'][name]['shape'][0]
                return [v for i in range(0,size,100) for v in read(name,i,min(100,size-i))]
            def series(name,values):return {'name':name,'units':m['arrays'][name]['units'],'values':values}
            out=dict(schema_version='1.0',view=view,role=role,result_sha256=m['result_sha256'],configuration_sha256=m['configuration_sha256'],species_ids=ids,**FLAGS)
            if view=='peaks':
                t,e,i=map(full,('time_s','potential_V','current_A'))
                def peak(j):return dict(index=j,time_s=t[j],potential_V=e[j],current_A=i[j])
                a,b=int(np.argmin(i)),int(np.argmax(i))
                out.update(method='global sampled extrema; not fitted or cycle-specific',minimum=peak(a),maximum=peak(b),potential_difference_V=abs(e[b]-e[a]))
            elif view=='convergence':
                q=summary(key);out.update(scope='baseline numerical study; not experimental validation',metrics=q['convergence'],relative_limit=0.01,refinement_selected=q['refinement']['selected'])
            elif view in ('profile','contour'):
                c=1 if view=='profile' else count
                z=np.asarray(read('profiles_mol_m3',start,c))[:,ids.index(species),:].tolist()
                out.update(species=species,time=series('time_s',read('time_s',start,c)),distance=series('x_m',full('x_m')),concentration=series('profiles_mol_m3',z))
            else:
                names={'cv':['potential_V','current_A'],'flux':['reaction_flux_mol_m2_s'],'conservation':['balance_residual_mol','roundoff_added_mol'],'surface':['surface_mol_m3'],'inventory':['inventory_mol']}[view]
                out.update(start=start,time=series('time_s',read('time_s')),series=[series(k,read(k)) for k in names])
            return out
    return app

"""Resolution-aware first-cycle CV peaks on nonuniform time samples.

A three-point local quadratic in time estimates a smooth interior vertex. It is
not a baseline fit or experimental uncertainty bound. Flat maxima retain an
interval; turning/end points cannot establish a resolved reaction peak.
"""
import numpy as np


def cycle_bounds(result,cycle_index=1):
    """Inclusive sample bounds for a one-based triangular CV cycle."""
    if isinstance(cycle_index,bool) or int(cycle_index)!=cycle_index or cycle_index<1:
        raise ValueError('cycle_index must be a positive integer')
    applied=np.asarray(result['potential_V'],dtype=float)
    if applied.ndim!=1 or not np.isfinite(applied).all():raise ValueError('Cycle selection requires a finite potential trace')
    nonzero=np.flatnonzero(np.diff(applied)!=0)
    signs=np.sign(np.diff(applied)[nonzero])
    changes=np.flatnonzero(signs[1:]!=signs[:-1])
    turns=nonzero[changes]+1
    ordinal=int(cycle_index);start=0 if ordinal==1 else (int(turns[2*ordinal-3]) if len(turns)>2*ordinal-3 else None)
    if start is None or len(turns)<=2*ordinal-2:raise ValueError('Requested CV cycle is not present')
    end=int(turns[2*ordinal-1]) if len(turns)>2*ordinal-1 else len(applied)-1
    return start,end


def extract_peaks(result,current_key='current_A',potential_key='potential_V',threshold_A=1e-12,cycle_index=1):
    if cycle_index!=1:
        start,end=cycle_bounds(result,cycle_index)
        selected={k:np.asarray(result[k])[start:end+1] for k in {'time_s','potential_V',potential_key,current_key}}
        peaks=extract_peaks(selected,current_key,potential_key,threshold_A)
        for key in ['anodic','cathodic']:peaks[key]['sample_index']+=start
        peaks.update(cycle_index=int(cycle_index),cycle_start_index=start,cycle_end_index=end)
        return peaks
    cycle_bounds(result,cycle_index)
    t=np.asarray(result['time_s'],dtype=float);p=np.asarray(result[potential_key],dtype=float);i=np.asarray(result[current_key],dtype=float)
    applied=np.asarray(result['potential_V'],dtype=float)
    if len(t)<5 or not len(t)==len(p)==len(i)==len(applied) or not all(np.isfinite(a).all() for a in [t,p,i,applied]):raise ValueError('Peak extraction needs finite equal-length traces with at least five points')
    if np.any(np.diff(t)<=0):raise ValueError('Peak times must be strictly increasing')
    if threshold_A<0 or not np.isfinite(threshold_A):raise ValueError('Invalid peak detection threshold')
    delta=np.diff(applied);nonzero=np.flatnonzero(delta!=0)
    if len(nonzero)<2:raise ValueError('No potential sweep')
    signs=np.sign(delta[nonzero]);changes=np.flatnonzero(signs[1:]!=signs[:-1])
    if not len(changes):raise ValueError('No scan reversal')
    turning=int(nonzero[changes[0]]+1);end=int(nonzero[changes[1]]+1) if len(changes)>1 else len(t)-1
    forward=np.arange(turning+1);reverse=np.arange(turning,end+1)
    reducing=applied[turning]<applied[0]
    def peak(indices,polarity):
        values=polarity*i[indices];loc=int(np.argmax(values));index=int(indices[loc]);extreme=values[loc]
        flat=np.flatnonzero(np.isclose(values,extreme,rtol=1e-12,atol=max(1e-30,abs(extreme)*1e-14)))
        # Use the contiguous maximum plateau containing the selected extremum.
        left=loc;right=loc
        while left>0 and left-1 in flat:left-=1
        while right<len(indices)-1 and right+1 in flat:right+=1
        endpoint=left==0 or right==len(indices)-1
        base={'current_A':float(i[index]),'potential_V':float(p[index]),'time_s':float(t[index]),'sample_index':index,'resolved':False,'method':'discrete_extremum','status':'ENDPOINT' if endpoint else 'BELOW_THRESHOLD','sampling_resolution_V':None,'potential_interval_V':None}
        if endpoint or extreme<=threshold_A:return base
        if right-left>=2:
            a=int(indices[left]);b=int(indices[right]);tm=float((t[a]+t[b])/2);pv=float(np.interp(tm,t,p))
            base.update(time_s=tm,potential_V=pv,resolved=True,method='plateau_midpoint',status='FLAT_EXTREMUM',potential_interval_V=[float(min(p[a],p[b])),float(max(p[a],p[b]))],sampling_resolution_V=float(max(abs(p[a]-pv),abs(p[b]-pv))))
            return base
        ids=indices[loc-1:loc+2];x=t[ids]-t[index];scale=float(max(abs(x)))
        coeff=np.polyfit(x/scale,i[ids],2);a,b,c=coeff
        vertex=-b/(2*a) if a!=0 else np.inf
        valid=polarity*a<0 and x[0]/scale<=vertex<=x[-1]/scale
        resolution=float(max(abs(p[ids]-p[index])))
        base.update(resolved=True,status='RESOLVED',sampling_resolution_V=resolution,potential_interval_V=[float(min(p[ids])),float(max(p[ids]))])
        if valid:
            tm=float(t[index]+vertex*scale);pv=float(np.interp(tm,t,p));iv=float(np.polyval(coeff,vertex))
            base.update(current_A=iv,potential_V=pv,time_s=tm,method='local_quadratic_time')
        else:base.update(status='INTERPOLATION_INCONCLUSIVE')
        return base
    cath=peak(forward if reducing else reverse,-1);anod=peak(reverse if reducing else forward,1)
    resolved=cath['resolved'] and anod['resolved']
    return {'anodic':anod,'cathodic':cath,'peak_separation_V':float(anod['potential_V']-cath['potential_V']) if resolved else None,'first_cycle_end_index':end,'current_series':current_key,'potential_coordinate':potential_key,'status':'RESOLVED' if resolved and anod['status']=='RESOLVED' and cath['status']=='RESOLVED' else 'INCONCLUSIVE','note':'Quadratic interpolation and sample brackets are numerical diagnostics, not statistical confidence intervals.'}


def quantities(result,potential_key='potential_V',cycle_index=1):
    peaks=extract_peaks(result,potential_key=potential_key,cycle_index=cycle_index)
    start,end=cycle_bounds(result,cycle_index)
    charge=float(np.sum(result['faradaic_current_A'][start+1:end+1]*np.diff(result['time_s'][start:end+1])))
    return {'anodic_peak_A':peaks['anodic']['current_A'],'cathodic_peak_A':peaks['cathodic']['current_A'],'anodic_potential_V':peaks['anodic']['potential_V'],'cathodic_potential_V':peaks['cathodic']['potential_V'],'peak_separation_V':peaks['peak_separation_V'],'faradaic_charge_C':charge},peaks

"""Conservative observed-order/Richardson/GCI estimators.

A three-level monotonic sequence alone does not establish asymptotic behavior.
The default requires four levels and agreement of consecutive observed orders.
Zero/near-zero differences and oscillation produce INCONCLUSIVE, never 0% GCI.
"""
import numpy as np
_integral=np.trapezoid if hasattr(np,"trapezoid") else np.trapz


def richardson(values,refinements,order_relative_tolerance=.25,minimum_levels=4):
    q=np.asarray(values,dtype=float);h=np.asarray(refinements,dtype=float)
    def no(reason):return {'status':'INCONCLUSIVE','reason':reason,'observed_order':None,'extrapolated':None,'gci_relative':None,'gci_absolute':None}
    if len(q)!=len(h) or len(q)<minimum_levels:return no(f'At least {minimum_levels} independently refined levels required')
    if not np.isfinite(q).all() or not np.isfinite(h).all() or np.any(h<=0):return no('Nonfinite QOI or invalid refinement scale')
    ratios=h[:-1]/h[1:]
    if np.any(ratios<=1) or not np.allclose(ratios,ratios[0],rtol=1e-8,atol=0):return no('Uniform systematic refinement ratio is required')
    d=np.diff(q);noise=128*np.finfo(float).eps*max(float(np.max(abs(q))),1e-30)
    if np.any(abs(d)<=noise):return no('Differences are zero or dominated by arithmetic/peak resolution')
    if np.any(d[:-1]*d[1:]<=0):return no('Oscillatory/non-monotonic convergence')
    orders=np.log(abs(d[:-1]/d[1:]))/np.log(ratios[0])
    if np.any(orders<=.1) or np.any(orders>4.):return no('Divergent or implausible observed order')
    if np.max(abs(orders-orders[-1]))>order_relative_tolerance*max(abs(orders[-1]),.1):return no('Observed orders do not establish an asymptotic range')
    p=float(orders[-1]);den=ratios[-1]**p-1
    if abs(q[-1])<=noise or abs(den)<=1e-12:return no('Near-zero QOI or extrapolation denominator')
    ext=float(q[-1]+(q[-1]-q[-2])/den);error=float(1.25*abs(q[-1]-q[-2])/den)
    return {'status':'ASYMPTOTIC','reason':'Monotonic sequence with stable consecutive observed orders','observed_order':p,'observed_orders':orders.tolist(),'extrapolated':ext,'gci_absolute':error,'gci_relative':error/abs(float(q[-1])),'safety_factor':1.25,'refinement_ratio':float(ratios[-1])}


def curve_difference(candidate,reference):
    t=reference['time_s'];pred=np.interp(t,candidate['time_s'],candidate['current_A']);ref=reference['current_A']
    norm=float(np.sqrt(_integral(ref**2,t)))
    return float(np.sqrt(_integral((pred-ref)**2,t))/max(norm,1e-300))


def curve_gci(results,scales,order_relative_tolerance=.25):
    if len(results)<4:return {'status':'INCONCLUSIVE','reason':'Four curve levels required','gci_relative':None}
    t=results[-1]['time_s'];curves=[np.interp(t,r['time_s'],r['current_A']) for r in results]
    diffs=[curves[j+1]-curves[j] for j in range(len(curves)-1)]
    norms=np.array([np.sqrt(_integral(d*d,t)) for d in diffs]);reference=float(np.sqrt(_integral(curves[-1]**2,t)))
    ratios=np.asarray(scales[:-1])/np.asarray(scales[1:])
    def no(reason):return {'status':'INCONCLUSIVE','reason':reason,'gci_relative':None}
    if not np.allclose(ratios,ratios[0],rtol=1e-8) or ratios[0]<=1:return no('Nonuniform refinement ratios')
    if np.any(norms<=128*np.finfo(float).eps*max(reference,1e-300)):return no('Curve differences are below arithmetic resolution')
    orders=np.log(norms[:-1]/norms[1:])/np.log(ratios[0]);cosines=[]
    for j in range(len(diffs)-1):cosines.append(float(_integral(diffs[j]*diffs[j+1],t)/(norms[j]*norms[j+1])))
    if min(cosines)<.95:return no('Successive error curves are not aligned; asymptotic error shape unresolved')
    if np.any(orders<=.1) or np.any(orders>4) or np.max(abs(orders-orders[-1]))>order_relative_tolerance*orders[-1]:return no('Curve orders do not establish asymptotic convergence')
    gci=float(1.25*norms[-1]/((ratios[-1]**orders[-1]-1)*max(reference,1e-300)))
    return {'status':'ASYMPTOTIC','reason':'Stable curve order and aligned error shapes','observed_order':float(orders[-1]),'observed_orders':orders.tolist(),'error_shape_cosines':cosines,'gci_relative':gci,'safety_factor':1.25}

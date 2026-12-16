"""Stable electrode-face Schur complement and explicit positivity accounting.

h_O/h_R include the implicit diffusion response dt/dx and the half-cell
resistances dx/(2D), in s/m. A/B are base amounts in mol/m3 of mixture.
"""
import numpy as np


def face_kinetics(A,B,hO,hR,k0,epsilon,alpha,beta,eta):
    """Exact scalar elimination of linear face concentrations at fixed E_int.

    r=(ka*A-kb*B)/(1+ka*hO+kb*hR), ka=k0 exp(-alpha beta eta)/epsilon.
    Positive face expressions avoid subtractive cancellation near diffusion limits.
    Exponent normalization is algebraically exact; no overpotential/rate clipping.
    """
    if min(A,B)<0:raise ValueError('Negative base concentration in electrode solve')
    if min(hO,hR,k0,epsilon,beta)<=0 or not 0<alpha<1:raise ValueError('Invalid face kinetic coefficient')
    logk=np.log(k0/epsilon);la=logk-alpha*beta*eta;lb=logk+(1-alpha)*beta*eta
    if not np.isfinite([la,lb]).all():raise ValueError('Unrepresentable overpotential in BV kinetics')
    shift=max(0.,la+np.log(hO),lb+np.log(hR))
    ka=np.exp(la-shift);kb=np.exp(lb-shift);one=np.exp(-shift)
    den=one+ka*hO+kb*hR
    r=(ka*A-kb*B)/den
    ca=(A*(one+kb*hR)+hO*kb*B)/(den*epsilon)
    cb=(B*(one+ka*hO)+hR*ka*A)/(den*epsilon)
    left=r*one;right=epsilon*(ka*ca-kb*cb)
    scale=max(abs(left),epsilon*(abs(ka*ca)+abs(kb*cb)),1e-300)
    return float(r),float(ca),float(cb),float(abs(left-right)/scale)


def check_positivity(values,scale,tolerance=None):
    """Reject material negatives; explicitly account for roundoff corrections.

    Returns corrected vector, pre-correction minimum, count and concentration sum
    added by correction. Callers export all corrections and their inventory effect.
    """
    values=np.asarray(values)
    if not np.isfinite(values).all():raise ValueError('Nonfinite concentrations')
    tol=float(tolerance) if tolerance is not None else 256*np.finfo(float).eps*max(float(scale),1.)
    if not np.isfinite(tol) or tol<0:raise ValueError('Invalid positivity tolerance')
    minimum=float(values.min())
    if minimum < -tol:raise ValueError(f'Negative concentration {minimum:.6g} exceeds declared roundoff tolerance {tol:.6g}')
    negative=values<0;count=int(negative.sum());correction=float(-values[negative].sum())
    if count:
        values=values.copy();values[negative]=0.
    return values,minimum,count,correction

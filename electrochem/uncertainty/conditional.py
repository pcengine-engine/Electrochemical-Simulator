"""Conditional product moments for the independently sampled synthetic fixture."""
import numpy as np

VERSION = "independent-product-moments-v1"
THETA = [1, 2, 3, 5]


def conditional_indices(y, rows, *, invariant=()):
    """Use A/B and H_j=A with theta column j from B, and integrate A and C."""
    y, rows = np.asarray(y, float), np.asarray(rows, float)
    if (y.ndim != 3 or y.shape[0] != 8 or y.shape[1] < 2
            or rows.shape != (*y.shape[:2], 6) or not np.isfinite(y).all()
            or not np.isfinite(rows).all() or np.any(rows <= 0)):
        raise ValueError("invalid matched pick-freeze data")
    invariants = set(invariant)
    normalized = y / (rows[..., 0]*rows[..., 4])[..., None]
    normalized[..., list(invariants)] = y[..., list(invariants)]
    return conditional_moments(*normalized[:2], normalized[np.array(THETA)+2],
                               invariant=invariants)


def reduced_design(points, model, *, invariant=()):
    """Evaluate six blocks at unit area/inventory for an eight-dimensional net."""
    points = np.asarray(points, float)
    if (points.ndim != 2 or points.shape[1] != 8 or len(points) < 2
            or not np.isfinite(points).all() or np.any((points < 0) | (points > 1))):
        raise ValueError("expected an 8D unit cube design")
    a,b = np.split(.95+.1*points,2,axis=1)
    blocks = np.repeat(a[None],6,axis=0)
    blocks[1] = b
    for j in range(4):
        blocks[2+j,:,j] = b[:,j]
    rows = np.ones((6,len(a),6))
    rows[...,THETA] = blocks
    values = np.asarray(model(rows.reshape(-1,6))).reshape(6,len(a),-1)
    return conditional_moments(*values[:2], values[2:], invariant=invariant)


def conditional_moments(a, b, h, *, invariant):
    invariants = list(set(invariant))
    if not all(np.isfinite(x).all() for x in (a,b,h)):
        raise ValueError("nonfinite conditional response")
    v = .05**2/3
    second = 1+v
    pooled = np.concatenate((a, b))
    mean = pooled.mean(0)
    variance = pooled.var(0, ddof=1)
    m2 = np.full(a.shape[-1], second**2)
    m2[list(invariants)] = 1
    denominator = m2*variance+(m2-1)*mean**2
    if np.any(denominator <= 0):
        raise ValueError("zero conditional variance")
    first = np.zeros((6, a.shape[-1]))
    total = first.copy()
    first[THETA] = (variance - np.mean((b-h)**2, axis=1)/2)/denominator
    total[THETA] = m2*np.mean((a-h)**2, axis=1)/(2*denominator)
    for j in (0, 4):
        first[j] = v*mean**2/denominator
        total[j] = v*second*(variance+mean**2)/denominator
        first[j, list(invariants)] = total[j, list(invariants)] = 0
    return np.array([first, total])

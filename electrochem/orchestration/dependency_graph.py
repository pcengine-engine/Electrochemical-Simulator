"""Bounded deterministic screening DAG; no solver assignment."""
from dataclasses import dataclass
from .property_models import REGISTRY, screen_model
from ..domain.schemas import ParameterRecord, ParameterBundle, Evidence, Applicability

@dataclass(frozen=True)
class Edge:
    upstream: str
    output: str
    input: str

@dataclass(frozen=True)
class Node:
    identifier: str
    model: str
    request_json: str
    context: str
    edges: tuple[Edge, ...] = ()

@dataclass(frozen=True)
class Outcome:
    identifier: str
    status: str
    records: tuple[str, ...] = ()
    reason: str = ''


def resolve(nodes: tuple[Node, ...]) -> tuple[Outcome, ...]:
    """Explicit graph, no inferred aliases or promotion of screening outputs."""
    by = {n.identifier: n for n in nodes}
    if len(by) != len(nodes) or any(not k.strip() for k in by):
        raise ValueError('duplicate or empty node ID')
    requests = {}
    for n in nodes:
        if n.model not in REGISTRY or not n.context.strip():
            raise ValueError('unsupported model or missing context')
        r = REGISTRY[n.model].request_type.from_json(n.request_json)
        requests[n.identifier] = r
        names = {p.name for p in r.inputs.parameters}
        for e in n.edges:
            if e.upstream not in by or e.input in names:
                raise ValueError('unknown upstream or duplicate input binding')
            names.add(e.input)
    order = []
    pending = set(by)
    while pending:
        ready = sorted(k for k in pending if all(e.upstream in order for e in by[k].edges))
        if not ready:
            raise ValueError('circular dependency')
        order.extend(ready)
        pending.difference_update(ready)
    results = {}
    for k in order:
        n, r = by[k], requests[k]
        try:
            inputs = list(r.inputs.parameters)
            for e in n.edges:
                parent = by[e.upstream]
                if (parent.model, n.model, e.output, e.input) != ('conductivity','resistance','effective_S_m','kappa') or parent.context != n.context:
                    raise ValueError('unsupported or incompatible screening binding')
                upstream = results[e.upstream]
                if upstream.status != 'SCREENED':
                    raise ValueError('upstream unresolved: '+e.upstream)
                matches = [p for p in map(ParameterRecord.from_json, upstream.records) if p.name == e.output]
                if len(matches)!=1:
                    raise ValueError('missing upstream output')
                p = matches[0]
                if p.evidence != Evidence.ESTIMATED or p.applicability != Applicability.PROXY or p.quantity is None:
                    raise ValueError('invalid screening output')
                p.name = e.input
                inputs.append(ParameterRecord.from_json(p.to_json()))
            r.inputs = ParameterBundle(parameters=inputs)
            records = screen_model(n.model,r)
            ok = bool(records) and all(p.quantity is not None and p.evidence == Evidence.ESTIMATED and p.applicability == Applicability.PROXY for p in records)
            results[k] = Outcome(k,'SCREENED' if ok else 'UNRESOLVED',tuple(p.to_json() for p in records),'' if ok else 'provider refusal')
        except (ValueError, ArithmeticError) as exc:
            results[k] = Outcome(k,'UNRESOLVED',reason=str(exc))
    return tuple(results[k] for k in order)

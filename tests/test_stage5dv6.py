from test_stage5dv import make,p
from electrochem.general_cv import value
from electrochem.extensions.resolvability import assess

def test_map():
    q=make('fork',1e-8,240,.005,.0006)
    assert assess(q)['numerical_status']=='NUMERICALLY_UNRESOLVED'
    for pair in q.pairs:
        for key in ('start','vertex','end'): setattr(pair,key,p('E',value(getattr(pair,key),'V')-.2,'V'))
    d=assess(q); assert d['resolvability_map_match']['all_checks_pass']; assert d['numerical_status']=='EXPLORATORY_ONLY'; assert d['experimental_validity']=='NOT_VALIDATED'
    for pair in q.pairs: pair.grid_points=241
    assert assess(q)['resolvability_map_match'] is None
    assert assess(q)['numerical_status']=='EXPLORATORY_ONLY'

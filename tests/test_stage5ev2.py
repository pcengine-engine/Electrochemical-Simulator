import pytest
from decimal import Decimal
from test_stage5ev import case
from test_stage5e import make_activity
from electrochem.extensions.activity_startup import startup
from electrochem.extensions.activity_network import run_activity_network
@pytest.mark.parametrize('top',['fork','chain','merge'])
def test_startup(top):
 q=make_activity(2.) if top=='fork' else case(top)
 d=startup(q)
 assert all(Decimal(r['scaled_difference'])<Decimal('1e-12') for r in d['reactions'])
 assert d['initialized_current_A']==0
 assert run_activity_network(q)['current_A'][0]==0
 assert all(Decimal(s['timescale_s'])>0 for r in d['reactions'] for s in r['directions'])

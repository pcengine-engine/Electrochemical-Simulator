"""Route-specific source and runtime inventory, not a legacy certificate."""
import hashlib,json,sys,platform,importlib.metadata as md
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FILES=('electrochem/__init__.py','electrochem/extensions/multi_cv.py','electrochem/general_cv.py','electrochem/activity_cv.py','electrochem/model.py','electrochem/numerical.py','electrochem/domain/__init__.py','electrochem/domain/schemas.py','requirements.txt','requirements-lock.txt','tests/test_stage5a.py','tests/test_stage5b.py','tests/test_stage5c.py','tests/test_stage5cv.py','scripts/stage5cv_coverage.py')
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def snapshot():
 return dict(route='cv.independent_couples.1',source_sha256={p:digest(ROOT/p) for p in FILES},python=sys.version,platform=platform.platform(),distributions={d.metadata['Name']:d.version for d in sorted(md.distributions(),key=lambda d:d.metadata['Name'].lower())},scope='Explicit local import closure and verification fixtures; installed distribution versions, not binary hashes; no locked-runtime or experimental certification')
if __name__=='__main__':
 print(json.dumps(snapshot(),indent=2,sort_keys=True))

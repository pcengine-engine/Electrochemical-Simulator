"""Conservative route source inventory: all electrochem Python sources, requirements and verification fixtures."""
import hashlib,json,sys,platform,importlib.metadata as md
from pathlib import Path
root=Path(__file__).resolve().parents[1]
files=sorted(set(root.glob('electrochem/**/*.py'))|set(root.glob('requirements*.txt'))|{root/'tests'/f'test_stage{x}.py' for x in ('5a','5b','5c','5cv','5d','5dv')}|{Path(__file__).resolve()})
print(json.dumps(dict(route='cv.shared_species.formal.1',source_sha256={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},python=sys.version,platform=platform.platform(),distributions={d.metadata['Name']:d.version for d in md.distributions()},scope='Conservative package-wide source inventory, not binary attestation or legacy certification'),indent=2,sort_keys=True))

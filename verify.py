#!/usr/bin/env python3
"""MVP 0.3 Alpha forward prediction, independent verification and mesh selection.
Existing run.py single/compare/fit/inventory interfaces remain supported.
"""
import argparse,json
from pathlib import Path
import numpy as np
from electrochem.model import load_config,save_outputs
from electrochem.alpha import run_simulation
from electrochem.verification import VerificationRunner,VerificationPolicy
from electrochem.optimisation import MeshOptimizer
from electrochem.registry import save_registry


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['simulate','verify','optimise'])
    parser.add_argument('--config',default='examples/mvp03_alpha.yaml');parser.add_argument('--policy',default='examples/mvp03_verification_policy.json');parser.add_argument('--out',default='reports/mvp03/cli')
    parser.add_argument('--candidates',help='JSON list of {grid_points,time_step_s}, uniform only')
    parser.add_argument('--reference',help='Existing verification_report.json and sibling runs directory; current source/physics/policy must match')
    args=parser.parse_args(argv);out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    try:
        c=load_config(args.config);save_registry(out/'equation_registry.yaml')
        if args.mode=='simulate':
            result=run_simulation(c);save_outputs(result.data,out,c);(out/'numerical_quality.json').write_text(json.dumps(result.numerical_quality,indent=2));(out/'run_provenance.json').write_text(json.dumps(result.provenance,indent=2));print('Forward solve completed: UNVERIFIED until independent studies pass.');return 0
        policy=VerificationPolicy.from_dict(json.loads(Path(args.policy).read_text()))
        if args.mode=='optimise' and args.reference:
            path=Path(args.reference);report=json.loads(path.read_text());label=report['reference_run'];raw=np.genfromtxt(path.parent/'runs'/label/'cv.csv',delimiter=',',names=True);results={label:{k:raw[k] for k in raw.dtype.names}}
        else:
            runner=VerificationRunner(c,policy,out/'verification' if args.mode=='optimise' else out);report=runner.run();results=runner.results
        if args.mode=='optimise':
            candidates=json.loads(Path(args.candidates).read_text()) if args.candidates else [{'grid_points':n,'time_step_s':dt} for n in [120,240,480] for dt in [.01,.005,.000625]]
            report=MeshOptimizer(c,policy,out/'optimisation').optimise(candidates,report,results)
            quality={'status':'NUMERICALLY_VERIFIED' if report['status']=='VERIFIED' else report['status'],'scope':'Candidate/control differences plus independently verified reference estimates; declared engineering policy, not an exact universal error bound','experimental_accuracy':'NOT_VERIFIED','selected_configuration_sha256':report['selection']['configuration_sha256'] if report.get('selection') else None}
            (out/'numerical_quality.json').write_text(json.dumps(quality,indent=2))
        print(json.dumps({'status':report['status'],'reason':report.get('reason',report.get('reasons')),'out':str(out)},indent=2))
        return 0 if report['status']=='VERIFIED' else (1 if report['status']=='FAILED' else 2)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError) as exc:
        failed={'status':'FAILED','reason':str(exc),'experimental_accuracy':'NOT_VERIFIED'}
        (out/'verification_report.json').write_text(json.dumps(failed,indent=2));(out/'numerical_quality.json').write_text(json.dumps(failed,indent=2));print(json.dumps(failed,indent=2));return 1

if __name__=='__main__':raise SystemExit(main())

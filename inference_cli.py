"""Joint CV inference, held-out validation, and conductivity calibration."""
import argparse,json
from pathlib import Path
from electrochem.model import load_config
from electrochem.inference import joint_fit,read_cv,calibrate_conductivity
from electrochem.orchestration.heldout_cv import heldout_bundle, load_experiment, validate_heldout

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['joint-fit','conductivity','held-out'])
    p.add_argument('input',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--bundle',type=Path,help='Write a replayable ZIP for held-out validation')
    args=p.parse_args()
    if args.bundle and args.mode!='held-out':
        p.error('--bundle requires held-out mode')
    if args.mode=='held-out':
        return run_heldout(args.input,args.out or Path('results/heldout_cv/report.json'),args.bundle,p)
    path=args.input;spec=json.loads(path.read_text());base=path.parent
    if args.mode=='conductivity':report=calibrate_conductivity(spec)
    else:
        datasets=[]
        for row in spec['datasets']:
            item={'config':load_config(base/row['config']),'data':read_cv(base/row['csv'])}
            if row.get('blank'):item['blank']=read_cv(base/row['blank'])
            if 'noise_sigma_A' in row:item['noise_sigma_A']=row['noise_sigma_A']
            datasets.append(item)
        report=joint_fit(datasets)
    out=args.out or Path('results/mvp02/inference.json')
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2,allow_nan=False));print(out)


def run_heldout(path, out, bundle, parser):
    if bundle and bundle.resolve() == out.resolve():
        parser.error('--out and --bundle must be different files')
    try:
        datasets, options = load_experiment(path)
        report = validate_heldout(datasets, **options)
        payload = json.dumps(report, indent=2, allow_nan=False)
        archive = heldout_bundle(report, datasets) if bundle else None
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload + '\n', encoding='utf-8')
        if bundle:
            bundle.parent.mkdir(parents=True, exist_ok=True)
            bundle.write_bytes(archive)
    except (ArithmeticError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{report['status']} {out}")
    return 0 if report['status'] in ('WITHIN_LIMITS', 'UNSCORED') else 1


if __name__=='__main__':raise SystemExit(main())

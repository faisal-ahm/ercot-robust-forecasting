"""Portable Month 3 CLI; defaults to this repository, not the shell directory."""
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))


def main():
    parser=argparse.ArgumentParser(description='Month 3 controlled failures and recovery')
    parser.add_argument('--stage',required=True,choices=['versions','preflight','fit-supplementary','pilot','freeze','run','verify','collect','analyze','validate','build-report','all'])
    parser.add_argument('--resume',action='store_true',help='Validate and reuse matching complete checkpoints')
    parser.add_argument('--quick',action='store_true',help='Validation: hashes and counts without rebuilding all metrics')
    args=parser.parse_args()
    from ercot_robust.robustness.experiments import check_versions,preservation,preflight,fit_supplementary,run_phase,freeze,collect,verify_replay,validate_artifacts
    if args.stage=='versions':print(json.dumps(check_versions(ROOT),indent=2));return
    check_versions(ROOT);preservation(ROOT)
    if args.stage=='preflight':preflight(ROOT)
    elif args.stage=='fit-supplementary':fit_supplementary(ROOT)
    elif args.stage=='pilot':run_phase(ROOT,'pilot',args.resume)
    elif args.stage=='freeze':freeze(ROOT)
    elif args.stage=='run':run_phase(ROOT,'holdout',args.resume)
    elif args.stage=='verify':verify_replay(ROOT,args.resume)
    elif args.stage=='collect':collect(ROOT)
    elif args.stage=='validate':validate_artifacts(ROOT,args.quick)
    elif args.stage in ('analyze','build-report'):
        from ercot_robust.analysis.robustness import analyze,build_report
        (analyze if args.stage=='analyze' else build_report)(ROOT)
    else:
        preflight(ROOT);fit_supplementary(ROOT);run_phase(ROOT,'pilot',args.resume);freeze(ROOT);run_phase(ROOT,'holdout',args.resume);verify_replay(ROOT,args.resume);collect(ROOT);validate_artifacts(ROOT)
        from ercot_robust.analysis.robustness import analyze,build_report
        analyze(ROOT);build_report(ROOT)


if __name__=='__main__':main()

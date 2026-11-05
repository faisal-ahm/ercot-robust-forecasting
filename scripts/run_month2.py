#!/usr/bin/env python3
"""Run the October clean-data benchmark from the frozen September input."""
from pathlib import Path
import argparse

from ercot_robust.modeling.benchmark import Benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--config", default="configs/month2.yaml")
    parser.add_argument("--output", help="Separate output directory for a new selection study")
    parser.add_argument("--stage", choices=["prepare", "validate", "freeze", "holdout", "analyze", "verify", "all"], default="validate")
    args = parser.parse_args()
    benchmark = Benchmark(args.root, args.config, args.output)
    if args.stage == "all":
        benchmark.prepare()
        if not (benchmark.output / "benchmark_spec.json").exists():
            benchmark.validate()
            benchmark.freeze()
        benchmark.holdout()
        from ercot_robust.analysis.forecasting import analyze_benchmark
        analyze_benchmark(benchmark)
        benchmark.verify()
    elif args.stage == "analyze":
        from ercot_robust.analysis.forecasting import analyze_benchmark
        analyze_benchmark(benchmark)
    else:
        getattr(benchmark, args.stage)()


if __name__ == "__main__":
    main()

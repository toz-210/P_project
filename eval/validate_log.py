#!/usr/bin/env python3
"""Validate every line of an experiment JSONL log without modifying it."""
import argparse
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.log_reader import read_log


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path, help='Path to llm_calls.jsonl')
    parser.add_argument("--running", action="store_true", help="Label a potentially in-flight tail; invalid records still fail validation")
    args = parser.parse_args(argv)
    log = read_log(args.log, running=args.running)
    for diagnostic in log.warnings:
        print(diagnostic, file=sys.stderr)
    if log.state != 'ok':
        print(f'FAIL: {len(log.records)} readable records; '
              f'{len(log.warnings)} diagnostic(s).')
        return 1
    print(f'PASS: {len(log.records)} records; all 17 required fields valid; '
          'run_id consistent.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

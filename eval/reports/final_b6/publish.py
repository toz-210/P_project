"""Extract reviewed aggregate results from the December study without local paths."""
import csv
import json
from pathlib import Path
import shutil
import sys


def publish(source, dest):
    report = json.loads((source / 'statistics.json').read_text())
    review = json.loads((Path(__file__).resolve().parents[2] / 'final_reviewed_commits.json').read_text())
    if (report['commit_review'] != review or report['duration_tolerance_sec'] != 2
            or not report['policies']['final_study_filter']
            or report['data_kind'] != 'experimental_archive_unverified'):
        raise ValueError('Expected the closed study with explicit approval and two-second tolerance')
    targets = {'mujs': 5, 'jq': 5, 'calc': 1}
    runs = report['runs']
    if len(runs) != 33 or len({r['meta']['run_id'] for r in runs}) != 33 or any(
            r['errors'] or r['cost_errors'] or r['coverage_errors'] or r['synthetic'] for r in runs):
        raise ValueError('Inspect run errors, missing results or duplicate identities')
    output = {k: report[k] for k in ('data_kind', 'commit_review', 'duration_tolerance_sec', 'policies')}
    output['cohorts'] = {}
    rows = []
    figures = []
    for cohort in report['cohorts']:
        cid = cohort['id']
        target = cohort['conditions']['target']
        n = targets.pop(target)
        groups = {g['fuzzer']: g for g in cohort['groups']}
        approved = 'reviewed:' + ','.join(sorted(review[target]['commits']))
        if cohort['conditions']['commit'] != approved or len(cohort['groups']) != 3:
            raise ValueError(f'Incomplete review for {target}')
        case = target == 'calc'
        item = output['cohorts'][target] = dict(id=cid, comparison_status='reviewed commits',
            scope='case study' if case else 'repeated study', groups={})
        for arm in ('afl', 'hyllfuzz', 'smart'):
            g = groups[arm]
            metrics = {k: g['metrics'][k] for k in ('C1_usd', 'P1_branches', 'total_tokens', 'C3_calls')}
            if g['repetitions_found'] != n or any(m['n'] != n for m in metrics.values()):
                raise ValueError(f'Check eligibility for {target}/{arm}')
            item['groups'][arm] = dict(metrics=metrics, branch_total=g['coverage_signature']['branch_total'],
                                       afl_comparison=g.get('afl_comparison'))
        pair, = [p for p in report['comparisons'] if p['cohort'] == cid and p['goals']]
        item['comparison'] = {k: pair[k] for k in ('first', 'second', 'goals', 'relative_means')}
        item['comparison']['tests'] = {k: pair['metrics'][k] for k in pair['goals']}
        for metric, goal in pair['goals'].items():
            test = pair['metrics'][metric]
            direction = 'reduction_percent' if metric == 'C1_usd' else 'retention_percent'
            if case and (goal['status'] != 'undetermined' or test['p_two_sided'] is not None):
                raise ValueError('Unexpected inference for a single case')
            rows.append(dict(target=target, scope=item['scope'], data_kind=report['data_kind'],
                             review=item['comparison_status'], metric=metric, n_smart=goal['n_smart'],
                             n_hyllfuzz=goal['n_hyllfuzz'], measure=direction,
                             value=pair['relative_means'][metric][direction], status=goal['status'],
                             U=test['u_first'], p_two_sided=test['p_two_sided'], A12=test['a12']))
        figures.extend(f'{cid}-{i:02d}.png' for i in ([12] if case else [7, 8, 12, 14]))
    if targets:
        raise ValueError('Missing targets')
    dest.mkdir()
    (dest/'results.json').write_text(json.dumps(output, indent=2, allow_nan=False)+'\n')
    with (dest/'comparison.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: 'N/A' if v is None else v for k, v in row.items()})
    (dest/'presentation.csv').write_text((source/'presentation.csv').read_text())
    for name in figures:
        shutil.copyfile(source/'figures'/name, dest/name)


if __name__ == '__main__':
    publish(Path(sys.argv[1]), Path(sys.argv[2]))

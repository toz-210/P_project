"""Optional offline PNG export. All statistics come from B6's validated report."""
import json
from pathlib import Path
import textwrap

COLORS = ('#2563a5', '#07877b', '#bb5d22', '#7852ac', '#475569')
COST = 'C1_usd'
NORM = 'normalized_C1_usd'
P1 = 'P1_branches'
TITLES = {
    1: 'API equivalent cost per run', 2: 'Cache-write policy sensitivity',
    3: 'Token usage per run', 4: 'Cumulative API cost by call end (estimate)',
    5: 'Cumulative branch coverage', 6: 'Coverage by cumulative API cost (estimate)',
    7: 'Cost reduction vs HyLLfuzz', 8: 'Coverage retention vs HyLLfuzz',
    9: 'Recorded calls and direct AFL imports', 10: 'Direct imports per call',
    11: 'Exact and incidental outcomes', 12: 'Individual repetitions',
    13: 'Branch count difference vs AFL', 14: 'E2 · additional branches per USD',
    15: 'Cost reduction · recorded vs timeout sensitivity'}
BARS = {1: ('USD', [(COST, 'Project')]),
        2: ('USD', [(COST, 'Project'), (NORM, 'Normalized')]),
        3: ('Tokens', [('C2_uncached', 'Uncached input'), ('C2_cache_write', 'Cache write'),
                       ('C2_cache_read', 'Cache read'), ('C2_output', 'Output')]),
        9: ('Count', [('C3_calls', 'Calls'), ('agent_imports', 'Direct imports')]),
        10: ('Mean run ratio', [('imports_per_call', 'Imports / call')])}


def draw(ax, number, groups, samples, comparisons):
    """Return False for unavailable data rather than plotting zero."""
    if number in (4, 5, 6):
        field = {4: 'cost_events', 5: 'time_curve', 6: 'cost_curve'}[number]
        ax.set_xlabel('Elapsed seconds' if number != 6 else 'Cumulative project C1 (USD)')
        ax.set_ylabel('Project C1 (USD)' if number == 4 else 'Covered branches (gcovr)')
        for i, group in enumerate(groups):
            paths = []
            for run in samples[i]:
                points = run[field]
                if not points:
                    continue
                if number == 4 and points[-1][0] < run['duration']:
                    points = points + [[run['duration'], points[-1][1]]]
                paths.append(points)
            for j, points in enumerate(paths):
                x, y = zip(*points)
                ax.step(x, y, where='post', color=COLORS[i % len(COLORS)], alpha=.78,
                        marker='o' if len(points) == 1 else None, linewidth=1.9,
                        label=f"{group['label']} · n={len(paths)}" if j == 0 else None)
        if not ax.lines:
            return False
        ax.legend(fontsize=9, frameon=False)
        return True

    if number in (13, 14):
        field = 'E2' if number == 14 else 'delta_branches'
        labels = []
        for group in groups:
            item = group.get('afl_comparison', {})
            if item.get(field) is None:
                continue
            bars = ax.bar(len(labels), item[field], width=.55, color=COLORS[len(labels) % len(COLORS)])
            ax.bar_label(bars, fmt='%.3f', padding=4)
            labels.append(f"{group['label']}\nn={item['n']} / AFL n={item['n_afl']}")
        if not labels:
            return False
        ax.set_ylabel('Mean count difference' + (' / USD' if number == 14 else ''))
    elif number in (7, 8, 15):
        keys = [(COST, 'Project'), (NORM, 'Normalized')] if number == 7 else [(P1, 'gcovr P1')]
        if number == 15:
            keys = [(COST, 'Recorded'), ('timeout_sensitivity', 'Imputed medians')]
        labels = []
        for pair in comparisons:
            if number == 15 and 'timeout_sensitivity' not in pair:
                continue
            if not pair['goals']:
                continue
            for j, (key, title) in enumerate(keys):
                relative = pair[key]['relative'] if key == 'timeout_sensitivity' else pair['relative_means'][key]
                value = relative['reduction_percent' if number != 8 else 'retention_percent']
                if value is None:
                    continue
                bar = ax.bar(len(labels), value, width=.55, color=COLORS[j])
                ax.bar_label(bar, fmt='%.2f%%', padding=4)
                labels.append(f"{pair['first']}\n{title} · n={relative['n_first']}/{relative['n_baseline']}")
        if not labels:
            return False
        threshold = 95 if number == 8 else 30
        ax.axhline(threshold, linestyle='--', color='#b63444', linewidth=2,
                   label=f'Target {threshold}%')
        ax.set_ylabel('Percent')
        ax.legend(frameon=False, loc='upper left')
    else:
        labels = ['\n'.join(textwrap.wrap(g['label'], 24)) for g in groups]
        unit, series = BARS[number]
        drawn = False
        width = .78 / len(series)
        for j, (key, title) in enumerate(series):
            for i, group in enumerate(groups):
                item = group['metrics'][key]
                xpos = i + (j - (len(series)-1)/2) * width
                if not item['n']:
                    ax.text(xpos, 0, 'N/A', ha='center', va='bottom', color='#64748b', fontsize=9)
                    continue
                drawn = True
                bar = ax.bar(xpos, item['mean'], width=width*.92, color=COLORS[j],
                             label=title if i == 0 else None)
                ax.bar_label(bar, labels=[f"{item['mean']:,.5g}\nn={item['n']}"], padding=3, fontsize=9)
        if not drawn:
            return False
        ax.set_ylabel(unit)
        if len(series) > 1:
            from matplotlib.patches import Patch
            ax.legend(handles=[Patch(label=t, color=COLORS[j]) for j, (_, t) in enumerate(series)],
                      frameon=False, ncol=len(series), loc='upper center')
    ax.set_xticks(range(len(labels)), labels, fontsize=10)
    ax.set_xlim(-.55, len(labels)-.45)
    ax.margins(y=.25)
    return True


def distribution(axes, groups, samples):
    drawn = False
    for ax, key, title in zip(axes, [COST, P1], ['Project C1 (USD)', 'Covered branches (gcovr)']):
        labels = []
        for i, group in enumerate(groups):
            runs = [r for r in samples[i] if r['values'][key] is not None]
            labels.append(group['label'].split(' / ')[0] + f'\nn={len(runs)}')
            for j, run in enumerate(runs):
                drawn = True
                x = i + (j - (len(runs)-1)/2)*.65/len(runs)
                y = run['values'][key]
                ax.scatter(x, y, color=COLORS[i % len(COLORS)], s=50)
                ax.annotate(str(run.get('evaluated_rep', run['meta']['rep'])), (x, y), xytext=(0, 7),
                            textcoords='offset points', ha='center', fontsize=9)
        ax.set_xticks(range(len(groups)), labels, fontsize=9)
        ax.set_xlim(-.55, len(groups)-.45)
        ax.set_ylabel(title)
        ax.margins(y=.2)
        if not any(r['values'][key] is not None for rows in samples for r in rows):
            ax.text(.5, .5, 'N/A', transform=ax.transAxes, ha='center')
    return drawn


def export(report, destination, *, submission=False):
    """Separate cohorts and isolate each optional rendering failure."""
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    folder = Path(destination) / 'figures'
    folder.mkdir()
    index = {}
    by_path = {run['path']: run for run in report['runs']}
    for cohort in report['cohorts']:
        cond, cid = cohort['conditions'], cohort['id']
        groups = cohort['groups']
        samples = [[by_path[p] for p in g['run_paths'] if not by_path[p]['errors']] for g in groups]
        comparisons = [p for p in report['comparisons'] if p['cohort'] == cid]
        signatures = {json.dumps(g['coverage_signature'], sort_keys=True) for g in groups
                      if g['coverage_signature']}
        for number, title in TITLES.items():
            if number > 12 and not submission:
                continue
            name = f'{cid}-{number:02d}.png'
            if number == 11:
                index[name] = 'N/A: no agreed, linked call-level target and edge verdicts'
                continue
            if number in (5, 6, 12) and len(signatures) > 1:
                index[name] = 'N/A: incompatible P1 measurement signatures'
                continue
            fig = None
            try:
                fig, axes = plt.subplots(1, 2 if number == 12 else 1,
                                         figsize=(max(13, 3.5*len(groups)), 7.3))
                fig.subplots_adjust(left=.085, right=.97, top=.79, bottom=.22, wspace=.28)
                for ax in fig.axes:
                    ax.spines[['top', 'right']].set_visible(False)
                    ax.set_axisbelow(True)
                    ax.grid(axis='y', color='#dce4ed', linewidth=.8)
                ok = (distribution(axes, groups, samples) if number == 12
                      else draw(axes, number, groups, samples, comparisons))
                if not ok:
                    index[name] = 'N/A: no eligible observations or comparison'
                    continue
                kind = 'SYNTHETIC DEMO' if report['data_kind'] == 'demonstration' else 'Archive · verify provenance'
                if cond['commit'].startswith('reviewed:'):
                    kind += ' · reviewed commits'
                fig.text(.06, .91, title, size=21, weight='bold', color='#162e49')
                fig.text(.06, .85, f"{kind}   /   {cond['target']}   /   {cond['duration_sec']} s planned   /   {cid}   /   n = independent runs", size=12)
                fig.text(.06, .068, 'Project C1: USD 2.50 per million cache writes   /   Normalized: USD 2.00   /   API equivalents, not invoiced charges', size=10)
                fig.text(.06, .028, 'n < 5 is incomplete. Lines and numbered dots represent individual runs. Imports per call are not a success rate.', size=10)
                fig.savefig(folder / name, dpi=160, bbox_inches='tight', pad_inches=.25)
                index[name] = title
            except Exception as exc:
                index[name] = f'Export failed: {exc}'
            finally:
                if fig is not None:
                    plt.close(fig)
    (folder / 'index.json').write_text(json.dumps(index, indent=2), encoding='utf-8')
    return index

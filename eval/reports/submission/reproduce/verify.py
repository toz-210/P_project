"""Cross-check the compact publication against the exact stored input tables."""
from pathlib import Path
import csv
import json
import math
import statistics
import xml.etree.ElementTree as ET

from PIL import Image

base=Path(__file__).resolve().parents[1]
charts=base.parents[2]/'docs/figures'
tables=base/'tables'
items=json.loads((tables/'final_results.json').read_text())
for key,rows in items.items():
    with (tables/(key+'.csv')).open(encoding='utf-8-sig') as f:
        for expected,actual in zip(csv.DictReader(f),rows,strict=True):
            assert expected.keys()==actual.keys()
            for k,v in actual.items():
                if v is None:
                    assert expected[k] in ('','N/A')
                elif type(v) in (float,int):
                    assert v==float(expected[k])
                else:
                    assert str(v)==expected[k]
runs=items['final_run_metrics']
checks=items['final_coverage']
assert len(checks)==len(runs)==len(set(r['run_id'] for r in runs))==33
assert {r['run_id'] for r in checks}=={r['run_id'] for r in runs}
assert len(items['final_statistics'])==6
for r in runs:
    cov,=[x for x in checks if x['run_id']==r['run_id']]
    assert cov['status_B4']=='complete' and cov['final_only']
    assert cov['covered']==r['P1_branches'] and math.isclose(cov['percent'],r['P1_percent'])
    assert r['P2_s'] is None
    assert r['run_id'] in (base/'appendix_B.md').read_text()
for g in items['final_summary']:
    members=[r for r in runs if r['target']==g['target'] and r['group']==g['group']]
    assert len(members)==g['n']==(1 if g['target']=='calc' else 5)
    for key,val in g.items():
        if key.startswith('mean_'):
            assert math.isclose(statistics.mean(r[key[5:]] for r in members),val)
for x in items['final_descriptive']:
    values=[r[x['metric']] for r in runs if r['target']==x['target'] and r['group']==x['group'] and r[x['metric']] is not None]
    assert len(values)==x['n']
    if values:
        for k,f in [('mean',statistics.mean),('median',statistics.median),('min',min),('max',max)]:
            assert math.isclose(f(values),x[k])
    for k,f in [('sample_variance',statistics.variance),('standard_deviation',statistics.stdev)]:
        if len(values)>1:assert math.isclose(f(values),x[k])
        else:assert x[k] is None
def svg(key):
    f,=(charts/'chapter05').glob(key+'*.svg')
    ET.parse(f)
    return f.read_text()
chapter=(base/'chapter05.md').read_text()
for x in items['final_objectives']:
    for key in ['C1_usd_reduction_pct','P1_branches_retention_pct']:
        value=f'{x[key]:.2f}%'
        assert value in chapter and value in svg('01')
for x in items['final_summary']:
    if x['target']=='calc':continue
    for n,key,fmt in [('02','mean_C1_usd','.4f'),('03','mean_P1_percent','.2f'),('04','mean_C3_calls','.1f')]:
        value=format(x[key],fmt)
        assert value in svg(n) and value in chapter
for x in items['final_statistics']:
    assert format(x['p_two_sided'],'.5f') in chapter
for k in ('baseline_new','M5_first_new','M5_all_new'):
    h=sum(r[k]>0 for r in items['final_m5_offline'])
    assert f'{h/60*100:.1f}%' in svg('07')
for p in charts.rglob('*.png'):
    assert p.name in (charts/'README.md').read_text()
    with Image.open(p) as img:
        if p.parent.name=='chapter05':
            assert min(img.info['dpi'])>=300
        img.verify()
print('PASS | 33 runs, 9 groups, 6 exact tests, 60 offline pairs')
print('PASS | CSV, JSON, group statistics, publication figures and report')

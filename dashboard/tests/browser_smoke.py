"""Optional browser checks. Playwright is a test-only tool, not a runtime dependency.

Run from the repository root:
    python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
"""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dashboard.server import Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Optional Chromium executable path')
    parser.add_argument('--screenshots', type=Path, help='Optional screenshot destination')
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright, expect
    fixture = Path(__file__).resolve().parents[2] / 'eval/fixtures/results/jq/smart/01'
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        # Keep the three copies in the fixture's numbered cohort, separate from pilots.
        afl, broken, m5 = (root/name/'01' for name in ('afl', 'broken', 'm5'))
        for directory in (afl, broken, m5):
            shutil.copytree(fixture, directory)
        (afl/'agent/llm_calls.jsonl').unlink()
        meta = json.loads((afl/'run_meta.json').read_text())
        meta.update(fuzzer='afl', run_id='jq-afl-01', model=None)
        (afl/'run_meta.json').write_text(json.dumps(meta))
        meta.update(fuzzer='smart', run_id='<img src=x onerror=alert(1)>')
        (broken/'run_meta.json').write_text(json.dumps(meta))
        with (broken/'agent/llm_calls.jsonl').open('a') as stream:
            stream.write('{"partial":')
        m5_meta = json.loads((m5/'run_meta.json').read_text())
        m5_meta['methods']['m5'] = True
        (m5/'run_meta.json').write_text(json.dumps(m5_meta))
        (m5.parent/'.runner').mkdir()
        (m5.parent/'.runner/01.json').write_text(json.dumps({'status':'failed','rep':1}))
        single = root / 'mujs/smart/01'
        shutil.copytree(fixture, single)
        single_meta = dict(m5_meta, target='mujs', methods={f'm{i}': i == 5 for i in range(1, 6)})
        (single/'run_meta.json').write_text(json.dumps(single_meta))
        server = ThreadingHTTPServer(('127.0.0.1',0), partial(Handler, runs=[fixture,afl,broken,root/'missing',m5,single]))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=args.browser, headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width':1440,'height':1080}, device_scale_factor=1)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('console', lambda msg: errors.append(msg.text) if msg.type=='error' else None)
                page.goto(base)
                expect(page.locator('.kpi-value')).to_have_text(['$0.027426','10','950','데이터 없음'])
                expect(page.locator('html')).to_have_attribute('lang','ko')
                expect(page.locator('h1')).to_have_text('실험 개요')
                expect(page).to_have_title('실험 개요 · Smart Fuzzer')
                expect(page.get_by_role('link', name='Smart Fuzzer', exact=True)).to_be_visible()
                expect(page.locator('.main-footer')).to_contain_text('Smart Fuzzer')
                expect(page.locator('svg.chart title').first).to_contain_text('발견한 Edge 추이')
                expect(page.locator('#content')).to_contain_text('24,566')
                expect(page.locator('#content')).to_contain_text('발견 경로 수 10')
                expect(page.locator('#content')).to_contain_text('02:00:00')
                expect(page.locator('#content')).not_to_contain_text('Roadblock')
                expect(page.locator('circle title').first).to_contain_text('초')
                page.locator('#target-select').select_option('mujs')
                page.check('#m5-only')
                key = page.locator('#run-select').input_value()
                for lang, label in [('en','M5 ONLY'), ('ko','M5 단독')]:
                    page.click('#language')
                    expect(page.locator('html')).to_have_attribute('lang',lang)
                    expect(page.locator('#run-select')).to_have_value(key)
                    expect(page.locator('#target-select')).to_have_value('mujs')
                    expect(page.locator('#m5-only')).to_be_checked()
                    expect(page.locator('#run-context')).to_contain_text(label)
                page.uncheck('#m5-only')
                page.locator('#target-select').select_option('')
                page.locator('#run-select').select_option(index=0)
                for tab, title in [('analytics','LLM 호출 분석'), ('comparison','실험 비교'), ('overview','실험 개요')]:
                    page.click(f'nav [data-page="{tab}"]')
                    expect(page.locator('h1')).to_have_text(title)
                    if tab == 'analytics':
                        level = page.locator('.stat-row').filter(has_text='레벨 0 · 호출 수')
                        expect(level).to_contain_text('33.3%')
                    for phrase in ('No data', 'SYNTHETIC FIXTURE', 'Unknown / disabled'):
                        expect(page.locator('body')).not_to_contain_text(phrase)
                page.locator('#run-select').select_option(index=2)
                expect(page.locator('#diagnostics ul')).to_contain_text('JSON 형식 오류')
                expect(page.locator('#run-context')).to_contain_text('불완전한 로그')
                page.locator('#run-select').select_option(index=4)
                expect(page.locator('#run-context')).to_contain_text('실패')
                page.locator('#run-select').select_option(index=0)
                page.click('#language')
                expect(page.locator('h1')).to_have_text('Experiment overview')
                expect(page).to_have_title('Overview · Smart Fuzzer')
                if args.screenshots:
                    args.screenshots.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(args.screenshots/'overview.png'),full_page=True)
                page.get_by_role('link',name='LLM Analytics').click()
                expect(page.locator('h1')).to_have_text('Inside the model activity')
                expect(page.locator('#run-context')).to_contain_text('SYNTHETIC FIXTURE')
                expect(page.locator('#content')).to_contain_text('Top 10% / 20% roadblocks token share')
                expect(page.locator('#content')).to_contain_text('No recorded solution: tokens / API cost')
                expect(page.locator('.kpi-value:visible')).to_have_text(['2','4','4','1','1'])
                page.locator('#advanced summary').click()
                expect(page.locator('#advanced .kpi-value')).to_have_text(['02:00:00','10','24,566','$0.027426','1.45%'])
                page.locator('#advanced summary').click()
                expect(page.locator('.stat-row').filter(has_text='Level 0 calls')).to_contain_text('33.3%')
                if args.screenshots:
                    page.screenshot(path=str(args.screenshots/'analytics.png'),full_page=True)
                page.get_by_role('link',name='Experiment Comparison').click()
                expect(page.locator('.compare-card')).to_have_count(4)
                expect(page.locator('.compare-card.smart')).to_have_count(2)
                expect(page.locator('.compare-card.smart').filter(has_text='m5')).to_contain_text('No data')
                expect(page.locator('.compare-card.afl')).to_contain_text('No data')
                expect(page.locator('.compare-card.hyllfuzz')).to_contain_text('No data')
                if args.screenshots:
                    page.screenshot(path=str(args.screenshots/'comparison.png'),full_page=True)
                for width in (390,768,1024,1920):
                    page.set_viewport_size({'width':width,'height':900})
                    for tab,title in [('overview','Experiment overview'),('analytics','Inside the model activity'),('comparison','Compare the experiments')]:
                        page.goto(base+'/#'+tab)
                        expect(page.locator('h1')).to_have_text(title)
                        page.wait_for_selector('.panel')
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width,tab)
                page.goto(base+'/#overview')
                page.wait_for_selector('.kpi-value')
                if args.screenshots:
                    page.set_viewport_size({'width':390,'height':844})
                    page.screenshot(path=str(args.screenshots/'mobile.png'),full_page=True)
                page.locator('#run-select').select_option(index=1)
                expect(page.locator('.kpi-value')).to_have_text(['No data','No data','950','No data'])
                page.locator('#run-select').select_option(index=2)
                expect(page.locator('#diagnostics')).to_be_visible()
                expect(page.locator('#run-context')).to_contain_text('<img src=x onerror=alert(1)>')
                assert page.locator('#run-context img').count()==0
                expect(page.locator('.kpi-value')).to_have_text(['No data','10','950','No data'])
                page.locator('#run-select').select_option(index=4)
                expect(page.locator('#run-context')).to_contain_text('failed')
                page.get_by_role('link',name='LLM Analytics').click()
                expect(page.locator('#content')).to_contain_text('M5')
                page.get_by_role('link',name='Overview').first.click()
                page.locator('#run-select').select_option(index=3)
                expect(page.locator('.kpi-value')).to_have_text(['No data']*4)
                page.locator('#run-select').select_option(index=0)
                page.locator('#m5-only').check()
                expect(page.locator('#run-select option')).to_have_count(1)
                expect(page.locator('#run-context')).to_contain_text('M5 ONLY')
                page.get_by_role('link',name='LLM Analytics').click()
                expect(page.locator('#content')).to_contain_text('30 s (inferred default)')
                expect(page.locator('#content')).to_contain_text('$0.027426 / $0.025376')
                expect(page.locator('#content')).to_contain_text('10 / 2')
                page.get_by_role('link',name='Overview').first.click()
                page.locator('#m5-only').uncheck()
                page.locator('#run-select').select_option(index=0)
                page.get_by_role('button',name='Refresh experiment data').click()
                page.wait_for_timeout(5500)
                expect(page.locator('.kpi-value')).to_have_text(['$0.027426','10','950','No data'])
                assert not errors, errors
                print('PASS: three pages, four viewport widths, fixture KPIs, run selection, missing/partial data, escaped metadata, manual and automatic refresh; m5 configuration separation, failed B5 status; no browser errors.')
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    main()

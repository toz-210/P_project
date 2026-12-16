from pathlib import Path
import sys,os,signal,subprocess,json,time
from playwright.sync_api import sync_playwright,expect
root=Path(sys.argv[1]); out=Path(sys.argv[2]);out.mkdir(exist_ok=True)
with sync_playwright() as pl:
 b=pl.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
 for single in (True,False):
  proc=subprocess.Popen([sys.executable,'-B','dashboard/server.py','--port','0',*([root/'calc/smart/01'] if single else ['--results-root',root,'--reviewed-commits','eval/final_commits.json'])],stdout=subprocess.PIPE,text=True)
  try:
   url=proc.stdout.readline().split()[3];print(url,single,flush=True)
   assert url.startswith('http://127.0.0.1:')
   p=b.new_page(viewport={'width':1920,'height':1330})
   errors=[]
   p.on('pageerror',lambda e:errors.append(str(e)))
   p.on('console',lambda e:errors.append(e.text) if e.type=='error' else None)
   p.set_default_timeout(16000)
   p.goto(url);p.wait_for_selector('.kpi')
   print('loaded',p.evaluate('runs.length'),p.evaluate('runs.filter(r=>r.p1).length'),flush=True)
   assert p.evaluate('runs.every(r=>r.p1&&r.state==="completed")')
   assert p.evaluate('runs.length')==(1 if single else 33)
   if single:
    expect(p.locator('#content')).to_contain_text('발견 경로 수 6,210')
    assert p.locator('.kpi-value').all_text_contents()[-1]=='118'
    assert p.evaluate("document.title.includes('Smart Fuzzer')")
    p.evaluate('document.fonts.ready')
    bottom=p.locator('.two-col').first.evaluate('e=>Math.ceil(e.getBoundingClientRect().bottom)+8')
    p.screenshot(path=out/'calc_overview.png',clip={'x':0,'y':0,'width':1920,'height':bottom})
    p.click('nav [data-page=comparison]')
    expect(p.locator('#content')).to_contain_text('6,487 / 26,794')
   else:
    for t,label,ratio in [('mujs','mujs-smart-m5_05','64.18%'),('jq','jq-smart-m5_05','46.02%')]:
     p.select_option('#target-select',t)
     key=p.evaluate('label=>runs.find(r=>r.label===label).key',label)
     p.select_option('#run-select',key)
     expect(p.locator('#content')).to_contain_text('누적 비용')
     p.evaluate('document.fonts.ready')
     if t=='jq':p.screenshot(path=out/'jq_overview.png',full_page=True)
     p.click('nav [data-page=comparison]')
     p.wait_for_function('()=>!!study',timeout=17000)
     print(t,p.locator('#content').inner_text().split('B6 본 실험')[-1][:205],flush=True)
     expect(p.locator('#content')).to_contain_text(ratio,timeout=10000)
     bottom=p.locator('.panel').filter(has_text='B6 본 실험 필터').last.evaluate('e=>Math.ceil(e.getBoundingClientRect().bottom)+8')
     assert 900<bottom<1330
     p.screenshot(path=out/(t+'_comparison.png'),clip={'x':0,'y':0,'width':1920,'height':bottom})
     p.click('nav [data-page=overview]')
   print('browser errors',errors,flush=True);assert not errors
   p.close()
  finally:
   proc.send_signal(signal.SIGINT); proc.wait(timeout=15)
 b.close()

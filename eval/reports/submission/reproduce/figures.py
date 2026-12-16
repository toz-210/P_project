"""Render the handoff figures from the exported run tables."""
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from pathlib import Path
from statistics import mean
import sys,os,csv
D=Path(sys.argv[1]);OUT=Path(sys.argv[2]);OUT.mkdir(exist_ok=True)
matplotlib.rcParams['svg.hashsalt']='closed-study'
def read(k):return list(csv.DictReader((D/(k+'.csv')).open(encoding='utf-8-sig')))
allrows=read('final_run_metrics')
def series(t,a,k):return [float(r[k]) for r in allrows if r['target']==t and r['group']==a]
def mu(t,a,k):return mean(series(t,a,k))
def n(t,a):return len(series(t,a,'C1_usd'))
labels=['AFL','HyLLfuzz','Smart Fuzzer']
arms=['afl','hyllfuzz','smart']
colors=['#75859b','#2562c2','#008474'];ink='#132c45';gray='#465c71';gold='#af560a'
ftroot=Path(os.environ.get('CJK_FONT_DIR','/usr/share/fonts/opentype/noto'))
def font(b=False):return FontProperties(fname=ftroot/('NotoSansCJK-'+('Bold' if b else 'Regular')+'.ttc'))
def text(x,y,s,size=15,c=ink,b=False,ha='left'):
 fig.text(x,y,s,fontsize=size,fontproperties=font(b),color=c,ha=ha,va='center')
def start(i,title,subtitle):
 global fig
 fig=plt.figure(figsize=(14,7.88),dpi=320,facecolor='white')
 text(.05,.93,f'SMART FUZZER     /     {i:02d}',12,colors[2],True)
 text(.05,.842,title,26,ink,True);text(.05,.757,subtitle,14,gray)
def finish(name,caption):
 text(.05,.058,caption,12,gray)
 fig.savefig(OUT/name,dpi=320)
 fig.savefig((OUT/name).with_suffix('.svg'),metadata={'Date':None})
 svg=(OUT/name).with_suffix('.svg')
 svg.write_text(''.join(line.rstrip()+'\n' for line in svg.read_text().splitlines()))
 plt.close(fig)
def panel(index,title,vals,names,cols,unit,fmt,limit=None,goal=0,dots=None):
 ax=fig.add_axes([.073+.482*index,.215,.39,.39]); text(.073+.482*index,.655,title,16,ink,True)
 h=limit or max(vals)*1.29
 ax.set_ylim(0,h);ax.set_axisbelow(True);ax.grid(axis='y',color='#e4eaf0')
 ax.set_xlim(-.62,len(vals)-.38)
 ax.spines[:].set_visible(False);ax.tick_params(length=0,labelcolor=gray,labelsize=11,pad=8)
 ax.set_xticks(range(len(names)),names,fontsize=13,fontproperties=font(True))
 ax.yaxis.set_major_locator(plt.MaxNLocator(5));ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f'{v:,.0f}'+unit))
 for j,(v,col) in enumerate(zip(vals,cols)):
  ax.bar(j,v,width=.49,color=col)
  high=v
  if dots:
   high=max(dots[j])
   ax.scatter([j+(l-(len(dots[j])-1)/2)*.067 for l in range(len(dots[j]))],dots[j],s=32,c=ink,edgecolors='white',zorder=3)
  ax.text(j,high+.045*h,fmt(v),ha='center',color=ink,fontsize=15,weight='bold')
 if goal:
  ax.axhline(goal,color=gold,lw=1.8,ls='--')
  text(.46+.482*index,.655,f'목표 {goal}%',13,gold,True,ha='right')
def names(t,first=0):return [f'{labels[j]}\nn={n(t,arms[j])}' for j in range(first,3)]
part=next(r['status'] for r in allrows if r['target']=='jq')
tag=f"MuJS 공식 5/5회     ·     jq {part} 5/{n('jq','smart')}회     ·     기준선 HyLLfuzz / Smart Fuzzer M5     ·     각 4시간"
start(1,'두 대상 모두 비용 절감과 분기 유지 목표를 충족했다',tag)
x=read('final_objectives')[:2]
for j,(key,title,limit,goal) in enumerate([('C1_usd_reduction_pct','C1  평균 비용 절감률',80,30),('P1_branches_retention_pct','P1  최종 분기 커버리지 유지율',145,95)]):
 panel(j,title,[float(r[key]) for r in x],['MuJS','jq'],[colors[2]]*2,'%',lambda v:f'{v:.2f}%',limit,goal)
finish('01_goals.png','비용은 기록 토큰의 API 환산액, 커버리지는 최종 gcovr 분기 수 기준입니다. 점선은 사전에 정한 서술적 판정선입니다.')
for j,(key,title,fmt,upper,lbl,foot) in enumerate([
 ('C1_usd','실행당 평균 API 환산 비용',lambda v:f'${v:.4f}',7.7,'USD','100만 토큰당 일반 입력 2.00, 캐시 쓰기 2.50, 읽기 0.10, 출력 10.00 USD를 적용했습니다. AFL의 LLM 비용은 0입니다.'),
 ('P1_percent','최종 gcovr 분기 커버리지',lambda v:f'{v:.2f}%',75,'%','분모는 MuJS 6,090개, jq 7,934개입니다. 시간별 측정값은 없습니다.'),
 ('C3_calls','실행당 평균 LLM 호출 수',lambda v:f'{v:.1f}',560,'회','시간 초과와 오류 호출을 포함합니다. M5의 입력 생성 방식과 호출 간격 제한의 영향을 분리할 수 없습니다.')],2):
 start(j,title,'막대는 그룹 평균, 점은 개별 실행입니다.    ·    실험당 4시간    ·    Smart Fuzzer는 M5만 사용')
 for i,t in enumerate(['mujs','jq']):
  first=0
  dist=[series(t,a,key) for a in arms[first:]]
  panel(i,('MuJS · 공식' if i==0 else 'jq · '+part)+'   /   '+lbl,[mean(a) for a in dist],names(t,first),colors[first:],('%' if j==3 else ''),fmt,upper,dots=dist)
 finish(f'{j:02d}_{key}.png',foot)
start(5,'calc  |  최종 커버리지와 저장 크래시','사례 연구    ·    비교군별 4시간 1회    ·    Smart Fuzzer M5    ·    통계 검정 제외')
for i,(title,key) in enumerate([('P1  최종 분기 커버리지','P1_percent'),('P6  AFL 고유 크래시 수','P6_AFL_unique_crashes')]):
 panel(i,title,[mu('calc',a,key) for a in arms],names('calc'),colors,'%' if i==0 else '',lambda v:f'{v:.2f}%' if i==0 else f'{v:.0f}')
finish('05_calc.png','P1 분모는 26,794개입니다. P6은 AFL의 중복 제거 기준으로 집계했으며 서로 다른 취약점의 개수는 확인하지 않았습니다.')
start(6,'비용 구성에 쓰인 실행당 평균 토큰 수','4시간 × 5회 평균    ·    입력에는 캐시 쓰기와 읽기가 포함됩니다.    ·    AFL은 LLM을 사용하지 않았습니다.')
for j,t in enumerate(['mujs','jq']):
 left=.061+j*.483
 text(left,.65,['MuJS','jq'][j]+'   /   토큰',17,ink,True)
 for k,lab in enumerate(['HyLLfuzz','Smart Fuzzer']):
  text(left+.273+k*.141,.58,lab,14,colors[k+1],True,'right')
 for i,(label,key) in enumerate([('일반 입력','C2_uncached'),('캐시 쓰기','C2_cache_write'),('캐시 읽기','C2_cache_read'),('출력','C2_output'),('전체','total_tokens')]):
  y=.5-i*.084
  text(left,y,label,14,ink,i==4)
  for j2,arm in enumerate(arms[1:]):
   v=mu(t,arm,key)
   x=left+.273+j2*.141
   text(x,y,f'{v:,.1f}',14,ink,i==4,'right')
   fig.add_artist(plt.Rectangle((x-.131,y-.036),.131*v/1600000,.009,transform=fig.transFigure,color=colors[j2+1]))
finish('06_tokens.png','밑줄 길이는 160만 토큰을 기준으로 한 비중입니다. 1,000토큰 미만의 작은 값은 숫자로 확인할 수 있습니다.')
pairs=read('final_m5_offline')
start(7,'같은 60개 문제에서 새 Edge가 관측된 비율','MuJS 보조 분석    ·    호출 시점의 큐와 비교    ·    같은 문제에서 여러 입력이 기여해도 한 번만 셉니다.')
hits=[sum(int(r[key])>0 for r in pairs) for key in ('baseline_new','M5_first_new','M5_all_new')]
panel(0,'새 Edge가 있는 문제의 비율',[100*h/len(pairs) for h in hits],['기존 방식','M5 첫 입력','M5 전체'],[colors[1],'#61a99d',colors[2]],'%',lambda v:f'{v:.1f}%',115)
text(.553,.632,'기존 방식과 M5 전체의 차이',16,ink,True)
text(.553,.492,f'+{(hits[2]-hits[0])*100/len(pairs):.0f}%p',36,colors[2],True)
for i,(label,h) in enumerate(zip(['기존 방식','M5 첫 입력','M5 전체'],hits)):
 text(.553,.38-i*.081,label,15,gray)
 text(.92,.38-i*.081,f'성공 {h}건   /   미관측 {len(pairs)-h}건',15,ink,True,'right')
finish('07_offline.png','기준선 호출에서 추출한 짝지은 표본입니다. 이 수치로 4시간 실험의 gcovr 분기 커버리지 증가율을 판단할 수 없습니다.')

"""Draw explanatory publication diagrams from the archived study schema."""
from pathlib import Path
import csv
import os
import sys

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch

dest = Path(sys.argv[1])
dest.mkdir(exist_ok=True)
matplotlib.rcParams['svg.hashsalt'] = 'publication-v1'
fonts = Path(os.environ.get('CJK_FONT_DIR', '/usr/share/fonts/opentype/noto'))
ink, gray, blue, teal = '#132c45', '#455d75', '#2562c2', '#00786f'
pale, mint = '#eff5fd', '#e6f5f1'


def label(x, y, s, size=14, color=ink, bold=False):
    font = 'Bold' if bold else 'Regular'
    fp = FontProperties(fname=fonts / f'NotoSansCJK-{font}.ttc')
    plt.text(x, y, s, va='center', fontsize=size, color=color, fontproperties=fp)


def begin(section, title, sub):
    fig = plt.figure(figsize=(14, 7.875))
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 100), ylim=(0, 56.25))
    ax.axis('off')
    label(5, 52, 'SMART FUZZER     /     ' + section, 12, teal, True)
    label(5, 47.3, title, 25, ink, True)
    label(5, 42.8, sub, 14, gray)


def box(x, y, w, title, detail, accent=False):
    patch = FancyBboxPatch((x,y-4.25), w, 8.5, boxstyle='round,pad=0,rounding_size=1',
                           facecolor=mint if accent else pale, linewidth=0)
    plt.gca().add_patch(patch)
    label(x+1.45, y+1.6, title, 15, teal if accent else blue, True)
    label(x+1.45, y-1.55, detail, 12, ink)


def arrow(x1,y1,x2,y2):
    plt.annotate('', xy=(x2,y2), xytext=(x1,y1),
                 arrowprops=dict(arrowstyle='-|>', color='#7e91a5',lw=1.55,mutation_scale=15))


def finish(name, note):
    plt.plot([5,95],[7.7,7.7], color='#dbe5f0', lw=1)
    label(5,4.3,note,12,gray)
    plt.savefig(dest / (name+'.png'),dpi=320)
    path = dest / (name+'.svg')
    plt.savefig(path, metadata={'Date':None})
    path.write_text(''.join(line.rstrip()+'\n' for line in path.read_text().splitlines()))
    plt.close()


begin('03   /   측정 단위','한 번의 호출과 여러 입력은 어떻게 집계되는가',
      'MuJS 본 실험 5회 합계    ·    호출, 저장 입력, 반입 입력의 단위가 다릅니다.')
metrics = Path(__file__).resolve().parents[3] / 'eval/reports/submission/tables/final_run_metrics.csv'
with metrics.open(encoding='utf-8-sig') as stream:
    rows = list(csv.DictReader(stream))
for y,arm,group,accent in [(33, 'HyLLfuzz','hyllfuzz',False), (21,'Smart Fuzzer','smart',True)]:
    sample = [r for r in rows if r['target']=='mujs' and r['group']==group]
    assert len(sample)==5
    calls, queued, accepted, plus, hits = [
        sum(int(r[key]) for r in sample)
        for key in ('C3_calls','queued_agent_ids','agent_imports','cov_inputs','cov_calls')]
    box(5,y,22,arm,f'LLM 호출 {calls:,}회',accent)
    arrow(27,y,31,y)
    box(31,y,17,'저장 입력',f'{queued:,}개',accent)
    arrow(48,y,52,y)
    box(52,y,17,'AFL 반입',f'{accepted:,}개',accent)
    arrow(69,y,73,y)
    box(73,y,22,'+cov 표시',f'입력 {plus:,}개 · 호출 {hits:,}회',accent)
label(5,12.3,f'Smart Fuzzer의 +cov 입력 {plus:,}개는 서로 다른 {hits:,}회 호출에서 나왔다.',17,teal,True)
finish('units','오류 호출은 저장 입력이 없을 수 있습니다. +cov는 큐 기록의 표시이며 공식 P1은 최종 gcovr 측정에서 가져옵니다.')

begin('04   /   시스템','Smart Fuzzer의 실험 기록과 두 가지 결과 화면',
      '한 실행의 현황을 보는 대시보드와 여러 실행을 비교하는 제출용 분석은 같은 기록을 사용합니다.')
box(5,28,23,'실험 기록','실행 ID · 대상 · 회차')
for y,heading,desc in [(34,'호출별 메타데이터','호출 시각 · 사용량 · 큐 기록'),(22,'종료된 실험 사본','JSONL · 실행 정보 · 최종 측정')]:
    arrow(28,28,35,y)
    box(35,y,27,heading,desc)
    arrow(62,y,69,y)
box(69,34,26,'대시보드 개요','실행별 누계 · Edge 추정치',True)
box(69,22,26,'공식 통계와 보고서','비용 절감률 · P1 유지율',True)
label(5,12.3,'완전한 최종 측정이 있을 때만 대시보드 비교 화면에서도 공식 P1을 표시한다.',16,ink,True)
finish('architecture','그림은 관측 자료의 흐름을 재구성한 것입니다. 실시간 Edge 곡선에서 시간별 분기 커버리지를 추정하지 않습니다.')

begin('04   /   평가','B1~B6에서 한 실행의 기록이 비교 결과가 되기까지',
      '저장된 결과의 검증 경로    ·    B4와 B5는 기존 산출물만 읽었습니다.')
for y,a,b,c,d in [(34,'B1   호출 로그 검증','필수 필드 · 모델 · 실행 ID','B2   비용과 토큰','기록 토큰 → C1~C5'),
                  (22,'B5   실행 조건 확인','종료 · 회차 · 커밋 · 시드','B4   분기 측정 대조','동일 실행의 분자와 분모')]:
    box(5,y,25,a,b)
    box(35,y,26,c,d)
    arrow(61,y,70,28)
arrow(30,34,35,34)
arrow(30,22,35,22)
box(70,28,25,'B6   독립 실행 비교','대상별 5회 · 사례 분리',True)
label(5,12.3,'B3 대시보드는 같은 실행의 비용과 측정값을 읽어 B6 결과와 대조한다.',16,teal,True)
finish('validation','B5와 B4는 별도의 증거입니다. 실행 ID로 연결한 뒤 비교 조건을 확인하며, 측정 누락은 0으로 집계하지 않습니다.')

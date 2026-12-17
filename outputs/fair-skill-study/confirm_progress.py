"""Render only experiment counters to one local, periodically overwritten, offline page."""
from pathlib import Path
from datetime import datetime
import time,json,sys
ROOT=Path(__file__).resolve().parent
RES=ROOT/'wiki-study'/'resources'
def read(p):
    return json.loads(p.read_text())
def bar(name,n,total,unit):
    return f'<section><div>{name}<b>{n} / {total} <small>{unit}</small></b></div><progress max="{total}" value="{n}"></progress></section>'
def update(done):
    rows=[]
    with (ROOT/'usage.jsonl').open() as fh:
        for k,l in enumerate(fh):
            if k<8713:continue
            try:rows.append(json.loads(l))
            except json.JSONDecodeError:pass
    api=len(rows);tokens=sum(r['input_tokens']+r['output_tokens'] for r in rows)
    last=datetime.fromisoformat(rows[-1]['at']).astimezone()
    now=datetime.now().astimezone()
    md=read(RES/'latest.json')
    def forward():
        return sum(len(read(p)['history']) for p in (ROOT/'confirm-study').glob('seed-*/set/state.json'))
    def count(a):
        return sum(len(read(f)['history']) for f in (ROOT/a).glob("seed-*/state.json"))
    def completed(a,pattern):return len(list((ROOT/a).glob(pattern)))
    status='运行记录已归档' if done else ('资源保护已启动，正在等电脑空闲' if md['paused_for'] else
        ('近 3 分钟没有新回复，可能在等待或重试' if (now-last).total_seconds()>180 else '近 3 分钟收到过模型回复'))
    refresh='' if done else '<meta http-equiv="refresh" content="45">'
    text=f'''<!doctype html><html lang="zh-Hans"><meta charset="utf-8">{refresh}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Skill-S · 实验进度</title>
<style>
body{{font:16px/1.6 system-ui,sans-serif;color:#1b3137;background:#f2f5f4;margin:auto;max-width:820px;padding:5vw}}
small,p,footer{{font-size:14px;color:#526669;font-weight:400}} h1{{font-size:30px;margin:0}} h2{{font-size:18px;margin:0 0 14px}} article{{background:white;padding:24px;margin:18px 0;border-radius:14px}}div{{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}}
strong{{display:block;color:#0a7467;font-size:28px;font-variant-numeric:tabular-nums}}progress{{accent-color:#137d72;height:12px;width:100%}}section{{margin:12px 0}} b{{font-variant-numeric:tabular-nums}}footer{{margin:8px 0}}
</style>
<small>SKILL-S   /   RESEARCH LOG</small>
<h1>实验进度</h1><div><b>{status}</b><small>香港时间 {now:%m-%d %H:%M:%S}</small></div>
<article><div><span>CityU 成功调用<strong>{api:,}</strong></span><span>CityU 累计 tokens<strong>{tokens:,}</strong></span><span>上次模型回复<strong>{last:%H:%M:%S}</strong></span></div>
<p>从 12 月 12 日晚这轮研究开始累计，包括探索、训练和测试。不同于 Codex 的每周额度。</p></article>
<article><h2>独立复验 · 训练编号 701–703 和 801–803</h2>
{bar('Skill-S · 修改完整步骤',forward(),216,'评估机会')}
{bar('SkillOpt · 增加显示精度',completed('confirm-study','seed-*/chain-*/final.json'),18,'整条训练链')}
{bar('测试前锁定所有文字',completed('confirm-study','cohort-*/frozen.json'),2,'批')}
{bar('重新生成代码并测试',completed('confirm-study','cohort-*/scores.json'),2,'批')}
<p>同一批的两边从相同的三条文字开始。每次训练 Skill-S 用 36 次机会，SkillOpt 用三条链各 12 次。只有完整的链才计数。先训练完六次再测试。</p></article>
<article><h2>换一份程序，优势还能保留吗？</h2>
{bar('Skill-S · 改进每轮的选择',count('stable-study'),216,'评估机会')}
{bar('固定最终文字，重新评估',completed('stable-study','cohort-*/scores.json'),2,'批')}
<p>复用同位置、同内容的记录，只有发生变化的部分才需要新调用。原始结果保留在下方。</p></article>
<article><h2>相同起点的正式比较 · 6 个训练 seed</h2>
{bar('Skill-S · 保留伪代码结构',count('neutral-skills'),216,'评估机会')}
{bar('Skill-S · 自由重写整份 skill',count('free'),216,'评估机会')}
{bar('SkillOpt · 原版训练器',completed('neutral-native','seed-*/chain-*/final.json'),18,'整条训练链')}
{bar('正式对照的测试',completed('neutral-study','cohort-*/results.json'),2,'批')}
{bar('自由重写版的测试',completed('free-study','cohort-*/results.json'),2,'批')}
<p>每个 seed 的 Skill-S 有 36 次评估机会。SkillOpt 从 3 个相同起点分别训练，每条 12 次。整条完成才计数。两个进度条不能用来比较速度或成绩。</p></article>
<article><h2>Mac 资源采样</h2>
<div><b>CPU 空闲 {md['idle']:.0f}%</b><b>磁盘剩余 {md['free_GiB']:.1f} GiB</b><b>实验目录 {md['study_MiB']:.0f} MiB</b></div>
<p>CPU 和磁盘余量为整台电脑的读数。目录大小包括历史实验，每约 10 分钟更新。</p></article>
<footer>这份记录只保存在本机。{'实验记录已停止刷新。' if done else '页面约每 45 秒刷新一次。如果上方时间停住了，请重新打开。'}</footer></html>'''
    p=ROOT/'confirm-progress.html'
    tmp=p.with_suffix('.tmp')
    tmp.write_text(text);tmp.replace(p)
if __name__=='__main__':
    t=time.monotonic()
    while True:
        end=(RES/'finished').exists()
        update(end)
        if end or '--once' in sys.argv:break
        time.sleep(40)

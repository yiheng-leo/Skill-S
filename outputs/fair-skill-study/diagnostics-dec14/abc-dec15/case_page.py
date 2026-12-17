"""A human-readable example showing why fresh implementations matter."""
from report_tools import *
def show(doc):
    data=load('same_text_case')
    assert len(data)==12
    def avg(k):return st.fmean(float(r[k])for r in data)
    a,b,g=[avg(k)for k in ('best','fixed_value','gain')]
    docs=[avg(f'slot{i}')for i in (1,2,3)]
    assert abs(a-b-g)<1e-7
    doc.start('C    /    Same text, different programs','同一条 skill 放在三个位置，也会出现 Gain',
              '这是 seed 91601 初始化时的真实记录。它说明了为什么还要专门做一次重复文本对照。')
    doc.lines(136,[
        '两个新提案都没能改动起点 S0。三个位置的英文指令完全相同。每个位置各做两次独立搜索，',
        'agent 最终写出 6 份不同的 CVRP 代码。下表每个位置的分数，是这个位置两次搜索结果的平均。'],13.5,21)
    doc.text(193,'同一批 12 道 CVRP selection 题，哪个位置表现最好？',15.3,True,teal)
    rows=[];marks={}
    for j,r in enumerate(sorted((v for v in data if int(v['display'])),key=lambda v:int(v['winner']))):
        win=int(r['winner'])
        marks[j,win]=teal
        rows.append(['CVRP '+r['case'][-2:]]+[d(r[f'slot{i}']) for i in (1,2,3)]+[str(win),d(r['best'])])
    rows.append(['12 题平均']+[d(q)for q in docs]+['各题不同',d(a)])
    doc.tbl(209,['地图','位置 1','位置 2','位置 3','获胜位置','逐题最高分'],rows,[1.35,1,1,1,1.1,1.3],
            rh=30,sz=13.1,hs=12.1,highlight={3},marks=marks)
    doc.text(378,'每个位置各展示领先幅度最大的一题。最后一行用全部 12 题计算，没有任何 CVRP 代码运行失败。',11.9,col=muted)
    doc.text(411,f'这 {f(g)} 分从哪里来？',15.3,True,teal)
    doc.lines(436,[
       f'总用同一个位置，选位置 2 最好，Fixed 是 {d(b)}。先看三份结果再逐题取最高分，Set 是 {d(a)}。',
       f'两者相差 {f(g)} 分。这个差距完全可能来自 agent 写出了不同的 heuristic，因为这里的 skill 文字根本没有变。'],13.3,21)
    doc.note(484,['所以我们还要问，如果让 agent 重新写一遍代码，原来在某道题上胜出的 skill 还会赢吗？',
                  '额外检查时，用两次搜索判断哪条 skill 更好，留一次验证。我们也把同一条 skill 放进三个位置作对照。'],62,12.8)
    doc.text(569,'这是一条说明机制的训练记录。正式的 120 道新题结果另算，表里的 3.29 不参与它们的平均。',11.8,col=muted)
if __name__=='__main__':
    doc=Doc();show(doc);doc.finalize(TMP/'case-check.pdf')

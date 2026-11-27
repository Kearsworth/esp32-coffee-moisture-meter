import math, json, statistics as st, html
Ca=4.0
def build(pts):
    (m1,d1),(m2,d2),(m3,d3)=pts
    def pl(d):
        if d<d2: return m1+(m2-m1)*(d-d1)/(d2-d1)
        return m2+(m3-m2)*(d-d2)/(d3-d2)
    y=[Ca/(Ca+d) for _,d in pts]
    r=(y[0]-y[1])/(y[1]-y[2]); k=r*(m3-m2)/(m2-m1); g=(m3-k*m1)/(k-1)
    be=(y[0]-y[1])*(m1+g)*(m2+g)/(m2-m1); al=y[0]-be/(m1+g)
    def hyp(d):
        yy=Ca/(Ca+d)
        return 40.0 if yy<=al else be/(yy-al)-g
    return lambda d: 0.5*(pl(d)+hyp(d))
LBL={'A':6.9,'B':11.3,'C':14.4}
pts=[
 # cond, bag, time, dC
 ('in','A','13:21',6.767),('in','A','13:40',6.500),('in','A','14:02',7.065),('in','A','14:27',6.822),
 ('in','B','13:29',14.806),('in','B','13:46',14.296),('in','B','14:07',14.867),('in','B','14:17',14.516),('in','B','14:31',14.989),
 ('in','C','13:33',16.134),('in','C','13:53',17.414),('in','C','14:13',16.648),('in','C','14:21',17.320),('in','C','14:36',17.666),
 ('early','B','16:33',15.211),('early','A','16:38',7.106),('early','C','16:43',17.442),('early','B','16:48',15.697),('early','A','16:57',7.163),
 ('early','C','17:01',17.950),('early','B','17:05',15.486),('early','A','17:08',7.533),('early','C','17:12',17.686),
 ('late','B','17:15',16.529),('late','C','17:25',18.868),('late','A','17:30',7.261),('late','B','17:34',16.189),
]
def means(cond):
    return [(LBL[b], st.mean([d for c,bb,t,d in pts if c in cond and bb==b])) for b in 'ABC']
f_fw=build(means(('early',)))          # firmware OUT_ALL 0
f_all=build(means(('early','late')))   # OUT_ALL 1
f_in=build(means(('in',)))             # indoor
CONDNAME={'in':'ในห้องแอร์ 13:17–14:36','early':'ข้างนอก 16:33–17:12','late':'ข้างนอก 17:15–17:35 (ใกล้ค่ำ ชื้น)'}
COND_SHORT={'in':'ในห้อง','early':'ข้างนอก (ต้น)','late':'ข้างนอก (ค่ำ)'}
SER={'in':1,'early':2,'late':3}
# ---- chart 1 geometry
W,H=760,460; L,R,T,B=56,150,20,46
x0,x1,y0,y1=5.0,19.5,5.0,18.0
X=lambda d: L+(d-x0)/(x1-x0)*(W-L-R)
Y=lambda m: T+(y1-m)/(y1-y0)*(H-T-B)
def path(f):
    ps=[]; d=x0; last=None
    while d<=x1+1e-9:
        m=f(d)
        if y0<=m<=y1: ps.append(f"{X(d):.1f},{Y(m):.1f}"); last=(d,m)
        d+=0.05
    return "M"+" L".join(ps), last
g=[]
for v in range(6,19,2):
    g.append(f'<line class="grid" x1="{L}" x2="{W-R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/><text class="tick" x="{L-8}" y="{Y(v)+4:.1f}" text-anchor="end">{v}</text>')
for v in range(6,19,2):
    g.append(f'<text class="tick" x="{X(v):.1f}" y="{H-B+18}" text-anchor="middle">{v}</text>')
g.append(f'<line class="axis" x1="{L}" x2="{W-R}" y1="{H-B}" y2="{H-B}"/>')
g.append(f'<text class="axlabel" x="{(L+W-R)/2:.0f}" y="{H-8}" text-anchor="middle">ΔC = C ตอนมีเมล็ด − C กล่องเปล่า (pF)</text>')
g.append(f'<text class="axlabel" transform="translate(14,{(T+H-B)/2:.0f}) rotate(-90)" text-anchor="middle">ความชื้น (%)</text>')
curves=[('in',f_in,'c-in','ตารางในห้อง'),('all',f_all,'c-all','ตาราง OUT_ALL 1'),('fw',f_fw,'c-fw','ตารางใน firmware (OUT_ALL 0)')]
ends=[]
for key,f,cls,name in curves:
    pth,last=path(f)
    g.append(f'<path class="curve {cls}" d="{pth}"/>')
    ends.append((Y(last[1]),X(last[0]),name))
ends.sort()
ly=[]
for yy0,xx0,name in ends:
    yy=yy0
    if ly and yy-ly[-1]<16: yy=ly[-1]+16
    ly.append(yy)
    g.append(f'<line class="leader" x1="{xx0:.1f}" y1="{yy0:.1f}" x2="{X(x1)+8:.1f}" y2="{yy:.1f}"/><text class="endlabel" x="{X(x1)+11:.1f}" y="{yy+4:.1f}">{html.escape(name.split(" (")[0])}</text>')
dots=[]; rows=[]
for i,(c,b,t,d) in enumerate(pts):
    m=f_fw(d); err=m-LBL[b]
    tip=f"{d:.2f} pF → {m:.2f} %|ถุง {b} ({LBL[b]} %) · {COND_SHORT[c]} {t}|firmware คลาด {err:+.2f} %MC"
    dots.append(f'<g class="pt s{SER[c]}" tabindex="0" data-tip="{html.escape(tip)}"><circle class="hit" cx="{X(d):.1f}" cy="{Y(LBL[b]):.1f}" r="12"/><circle class="dot" cx="{X(d):.1f}" cy="{Y(LBL[b]):.1f}" r="5"/></g>')
    rows.append((c,b,t,d,m,err))
chart1=f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="ΔC กับความชื้น: จุดข้อมูลทุกการเท และเส้นตาราง calibrate">{"".join(g)}{"".join(dots)}<line class="xhair" x1="0" x2="0" y1="{T}" y2="{H-B}" visibility="hidden"/><rect class="plot" x="{L}" y="{T}" width="{W-L-R}" height="{H-T-B}"/></svg>'
# ---- chart 2: residuals by bag
W2,H2=760,300; L2,R2,T2,B2=56,150,16,40
e0,e1=-2.5,2.5
Y2=lambda e: T2+(e1-e)/(e1-e0)*(H2-T2-B2)
band_w=(W2-L2-R2)/3
g2=[]
for v in [-2,-1,0,1,2]:
    g2.append(f'<line class="{"axis" if v==0 else "grid"}" x1="{L2}" x2="{W2-R2}" y1="{Y2(v):.1f}" y2="{Y2(v):.1f}"/><text class="tick" x="{L2-8}" y="{Y2(v)+4:.1f}" text-anchor="end">{("0" if v==0 else ("+" if v>0 else "−")+str(abs(v)))}</text>')
for i,b in enumerate('ABC'):
    cx=L2+band_w*(i+0.5); tol=0.02*LBL[b]
    g2.append(f'<rect class="band" x="{cx-band_w*0.42:.1f}" y="{Y2(tol):.1f}" width="{band_w*0.84:.1f}" height="{Y2(-tol)-Y2(tol):.1f}" rx="4"/>')
    g2.append(f'<text class="tick" x="{cx:.1f}" y="{H2-B2+18}" text-anchor="middle">ถุง {b} ({LBL[b]} %)</text>')
offs={'in':-0.28,'early':0.0,'late':0.28}
d2=[]
for c,b,t,d,m,err in rows:
    i='ABC'.index(b); cx=L2+band_w*(i+0.5)+offs[c]*band_w
    k=sum(1 for cc,bb,tt,dd,mm,ee in rows if cc==c and bb==b and tt<t)
    cx+=(k-2)*5
    tip=f"{err:+.2f} %MC|ถุง {b} ({LBL[b]} %) · {COND_SHORT[c]} {t}|ΔC {d:.2f} pF → {m:.2f} %"
    d2.append(f'<g class="pt s{SER[c]}" tabindex="0" data-tip="{html.escape(tip)}"><circle class="hit" cx="{cx:.1f}" cy="{Y2(err):.1f}" r="12"/><circle class="dot" cx="{cx:.1f}" cy="{Y2(err):.1f}" r="5"/></g>')
g2.append(f'<text class="note" x="{W2-R2+10}" y="{Y2(0)-6:.1f}">แถบจาง = คลาด ≤ 2 %</text><text class="note" x="{W2-R2+10}" y="{Y2(0)+10:.1f}">ของค่าบนถุง</text><text class="note" x="{W2-R2+10}" y="{Y2(0)+26:.1f}">(RMSE ได้เต็ม)</text>')
chart2=f'<svg viewBox="0 0 {W2} {H2}" role="img" aria-label="ความคลาดของ firmware ต่อการเทแต่ละครั้ง แยกตามถุงและสภาพ">{"".join(g2)}{"".join(d2)}</svg>'
# stats per condition
def rmse(c):
    es=[e for cc,b,t,d,m,e in rows if cc==c]; return math.sqrt(sum(e*e for e in es)/len(es))
trs="".join(f"<tr><td>{COND_SHORT[c]}</td><td>{b} ({LBL[b]})</td><td>{t}</td><td>{d:.3f}</td><td>{m:.2f}</td><td>{e:+.2f}</td></tr>" for c,b,t,d,m,e in rows)
legend="".join(f'<span class="key"><svg width="12" height="12"><circle class="dot s{SER[c]}" cx="6" cy="6" r="5"/></svg>{html.escape(CONDNAME[c])}</span>' for c in ('in','early','late'))
legend2="".join(f'<span class="key"><svg width="20" height="12"><line class="curve {cls}" x1="1" x2="19" y1="6" y2="6"/></svg>{html.escape(name)}</span>' for key,f,cls,name in reversed(curves))
page=f'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Moisture calibration</title><style>
:root{{color-scheme:light;--surface:#fcfcfb;--page:#f9f9f7;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--grid:#e1e0d9;--axis:#c3c2b7;--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--band:rgba(11,11,11,0.06);--border:rgba(11,11,11,0.10)}}
@media (prefers-color-scheme:dark){{:root:where(:not([data-theme="light"])){{color-scheme:dark;--surface:#1a1a19;--page:#0d0d0d;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;--s1:#3987e5;--s2:#d95926;--s3:#199e70;--band:rgba(255,255,255,0.07);--border:rgba(255,255,255,0.10)}}}}
:root[data-theme="dark"]{{color-scheme:dark;--surface:#1a1a19;--page:#0d0d0d;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;--s1:#3987e5;--s2:#d95926;--s3:#199e70;--band:rgba(255,255,255,0.07);--border:rgba(255,255,255,0.10)}}
body{{margin:0;background:var(--page);color:var(--ink);font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:820px;margin:0 auto;padding:20px 16px 40px}}
h1{{font-size:20px;margin:0 0 4px}} h2{{font-size:16px;margin:28px 0 4px}} p.sub{{color:var(--ink2);margin:0 0 12px}}
.card{{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 12px 6px;position:relative}}
.card svg{{width:100%;height:auto;display:block;overflow:visible}} .key svg{{flex:none;display:block}}
.grid{{stroke:var(--grid);stroke-width:1}} .axis{{stroke:var(--axis);stroke-width:1}}
.tick{{fill:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}} .axlabel{{fill:var(--ink2);font-size:12px}}
.note{{fill:var(--muted);font-size:11px}} .endlabel{{fill:var(--ink2);font-size:12px}} .leader{{stroke:var(--axis);stroke-width:1}}
.curve{{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}}
.c-fw{{stroke:var(--ink)}} .c-all{{stroke:var(--ink2);opacity:.55}} .c-in{{stroke:var(--muted);opacity:.55}}
.dot{{stroke:var(--surface);stroke-width:2}} .s1 .dot,.dot.s1{{fill:var(--s1)}} .s2 .dot,.dot.s2{{fill:var(--s2)}} .s3 .dot,.dot.s3{{fill:var(--s3)}}
.hit{{fill:transparent;cursor:pointer}} .pt:hover .dot,.pt:focus .dot{{stroke:var(--ink);stroke-width:2}} .pt:focus{{outline:none}}
.band{{fill:var(--band)}} .plot{{fill:transparent;pointer-events:none}} .xhair{{stroke:var(--axis);stroke-width:1}}
.legend{{display:flex;flex-wrap:wrap;gap:6px 16px;margin:4px 0 8px;color:var(--ink2);font-size:13px}} .key{{display:inline-flex;align-items:center;gap:6px}}
#tip{{position:fixed;pointer-events:none;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:6px 10px;font-size:13px;box-shadow:0 4px 14px rgba(0,0,0,.12);display:none;z-index:9;max-width:280px}}
#tip b{{display:block;font-size:14px;color:var(--ink)}} #tip span{{display:block;color:var(--ink2)}}
table{{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}} th,td{{text-align:right;padding:3px 8px;border-bottom:1px solid var(--grid)}} th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){{text-align:left}}
details{{margin-top:16px}} summary{{cursor:pointer;color:var(--ink2)}} ul{{color:var(--ink2);padding-left:18px}}
</style></head><body><main>
<h1>Moisture calibration — TGR-23</h1>
<p class="sub">ตาราง ΔC → ความชื้น ที่อยู่ใน firmware รุ่นส่งงาน (OUT_ALL 0) เทียบกับข้อมูลทุกการเท วันที่ 19 พ.ย. 2569</p>
<div class="legend">{legend}</div><div class="legend">{legend2}</div>
<div class="card" id="c1">{chart1}</div>
<h2>firmware อ่านคลาดเท่าไร ในแต่ละการเท</h2>
<p class="sub">ค่าที่ firmware คำนวณได้ − ค่าบนถุง (%MC) · RMSE: ในห้อง {rmse("in"):.2f} · ข้างนอก (ต้น) {rmse("early"):.2f} · ข้างนอก (ค่ำ) {rmse("late"):.2f}</p>
<div class="card">{chart2}</div>
<ul>
<li>เส้นดำคือตารางที่ firmware ใช้: ค่าเฉลี่ยของเส้นตรงเป็นท่อนกับโค้งผสมแบบอนุกรม ผ่านค่าเฉลี่ยของแต่ละถุงจากข้างนอก 16:33–17:12</li>
<li>จุดในห้องอยู่ทางซ้ายของเส้น (ΔC ต่ำกว่า) ถ้าวัดในห้องด้วยตารางนี้จะอ่านต่ำกว่าจริง ส่วนช่วงใกล้ค่ำ (ชื้นขึ้น) อยู่ทางขวา จะอ่านสูงกว่าจริง</li>
<li>ไม่รวมรอบ C เทพูนไม่ปาด (17:24, ΔC 19.58) และรอบที่เสียบชาร์จ/เทผิดขั้นตอน · ฉลากถุง A = 6.9 %</li>
</ul>
<details><summary>ตารางข้อมูลทั้งหมด ({len(rows)} การเท)</summary><table><thead><tr><th>สภาพ</th><th>ถุง (%)</th><th>เวลา</th><th>ΔC (pF)</th><th>firmware (%)</th><th>คลาด</th></tr></thead><tbody>{trs}</tbody></table></details>
</main><div id="tip" role="status"></div>
<script>
(function(){{
 const tip=document.getElementById('tip');
 function show(el,ev){{
  while(tip.firstChild) tip.removeChild(tip.firstChild);
  const parts=el.getAttribute('data-tip').split('|');
  parts.forEach((p,i)=>{{const n=document.createElement(i?'span':'b'); n.textContent=p; tip.appendChild(n);}});
  tip.style.display='block';
  let x,y; if(ev&&ev.clientX!==undefined){{x=ev.clientX;y=ev.clientY;}}else{{const r=el.getBoundingClientRect();x=r.left+r.width/2;y=r.top;}}
  const w=tip.offsetWidth,h=tip.offsetHeight; x=Math.min(Math.max(8,x+14),innerWidth-w-8); y=Math.max(8,y-h-10);
  tip.style.left=x+'px'; tip.style.top=y+'px';
 }}
 function hide(){{tip.style.display='none';}}
 document.querySelectorAll('.pt').forEach(el=>{{
  el.addEventListener('pointermove',e=>show(el,e)); el.addEventListener('pointerleave',hide);
  el.addEventListener('focus',()=>show(el)); el.addEventListener('blur',hide);
 }});
}})();
</script></body></html>'''
open('moisture_calibration.html','w',encoding='utf-8').write(page)
print("written", len(page), "bytes")
print("RMSE in/early/late", round(rmse('in'),2), round(rmse('early'),2), round(rmse('late'),2))
print("end values", [(n, round(f(x1),2)) for k,f,c,n in curves])

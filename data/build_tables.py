import math, statistics as st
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
    f=lambda d: 0.5*(pl(d)+hyp(d))
    return f,(al,be,g)
indoor={'A':[6.767,6.500,7.065,6.822],'B':[14.806,14.296,14.867,14.516,14.989],'C':[16.134,17.414,16.648,17.320,17.666]}
out_all={'A':[7.106,7.163,7.533,7.261],'B':[15.211,15.697,15.486,16.529,16.189],'C':[17.442,17.950,17.686,18.868]}
out_early={'A':[7.106,7.163,7.533],'B':[15.211,15.697,15.486],'C':[17.442,17.950,17.686]}
out_late={'A':[7.261],'B':[16.529,16.189],'C':[18.868]}
M={'A':6.9,'B':11.3,'C':14.4}
sets={'indoor':indoor,'out_all':out_all,'out_early':out_early}
tabs={}
for name,s in sets.items():
    pts=[(M[b],st.mean(s[b])) for b in 'ABC']
    f,p=build(pts); tabs[name]=f
    print(f"{name:10s} means " + " ".join(f"{b}:{st.mean(s[b]):.3f}" for b in 'ABC') + f"  hyp al={p[0]:.4f} be={p[1]:.4f} g={p[2]:.3f}")
print("\nmean error (pred-label) %MC and RMSE, per data group, for each table:")
groups={'indoor':indoor,'out_early':out_early,'out_late':out_late,'out_all':out_all}
for tn,f in tabs.items():
    line=f"table {tn:10s}|"
    for gn,g in groups.items():
        errs=[f(x)-M[b] for b in 'ABC' for x in g.get(b,[])]
        perbag=" ".join(f"{b}{st.mean([f(x)-M[b] for x in g[b]]):+.2f}" for b in 'ABC' if g.get(b))
        line+=f" {gn}: {perbag} rmse {math.sqrt(sum(e*e for e in errs)/len(errs)):.2f} |"
    print(line)

def knots(name):
    f=tabs[name]; s=sets[name]; dB=st.mean(s['B'])
    ks=sorted(set([round(3+0.5*i,3) for i in range(36)]+[round(dB,3)]))
    return ks,[f(k) for k in ks]
for name in ('out_early','out_all'):
    ks,ms=knots(name)
    print(f"\n// {name}: NK={len(ks)}")
    print("{"+", ".join(f"{k:g}" for k in ks)+"}")
    print("{"+", ".join(f"{m:.3f}" for m in ms)+"}")

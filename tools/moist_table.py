#!/usr/bin/env python3
"""Live experiment table for the moisture calibration (runs in the tmux results pane).

Reads new measurements from tools/m1-serial.log ("raw: T=... -> X pF" from the data-collection build,
or "Capacitance = X pF" from a button press) and files each one under the current label.

Current label = first line of tools/.moist_label, e.g.
    tare            empty box (C of box + wires)
    A 6.7           bag A, reference moisture 6.7 %
    E2-pour         any label without a number = protocol test, not used in the fit
Claude changes the label; the operator only measures.

Writes every point to event/notes/moisture_data.csv and a self-refreshing chart to
event/notes/outputs/moisture_fit.html (local file, open once in a browser; it reloads every 3 s).
No third-party packages.
"""
import csv
import datetime
import math
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "tools", "m1-serial.log")
LABEL = os.path.join(ROOT, "tools", ".moist_label")
CSV = os.path.join(ROOT, "event", "notes", "moisture_data.csv")
HTML = os.path.join(ROOT, "event", "notes", "outputs", "moisture_fit.html")

RAW = re.compile(r"raw: T=([\d.]+) us.*?→\s*(-?[\d.]+) pF")
PRESS = re.compile(r"Capacitance = (-?[\d.]+) pF")


def read_label():
    try:
        with open(LABEL, encoding="utf-8") as f:
            line = f.readline().strip()
    except OSError:
        return "unlabeled", None
    parts = line.split()
    if not parts:
        return "unlabeled", None
    try:
        return parts[0], float(parts[1]) if len(parts) > 1 else None
    except ValueError:
        return parts[0], None


def load_csv():
    rows = []
    if os.path.exists(CSV):
        with open(CSV, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["pF"] = float(r["pF"])
                r["M"] = float(r["M"]) if r["M"] else None
                rows.append(r)
    return rows


def append_csv(row):
    new = not os.path.exists(CSV)
    os.makedirs(os.path.dirname(CSV), exist_ok=True)
    with open(CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "label", "M", "pF", "T_us", "source"])
        w.writerow([row["time"], row["label"], "" if row["M"] is None else row["M"], f"{row['pF']:.3f}",
                    row.get("T_us", ""), row["source"]])


def mean_sd(v):
    m = sum(v) / len(v)
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else 0.0
    return m, sd


def polyfit(xs, ys, deg):
    """Least squares polynomial fit (deg 1 or 2) by normal equations. Returns coefficients [c0, c1, (c2)]."""
    n = deg + 1
    A = [[sum(x ** (i + j) for x in xs) for j in range(n)] for i in range(n)]
    b = [sum(y * x ** i for x, y in zip(xs, ys)) for i in range(n)]
    for c in range(n):  # Gauss-Jordan
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        if abs(A[p][c]) < 1e-12:
            return None
        A[c], A[p], b[c], b[p] = A[p], A[c], b[p], b[c]
        for r in range(n):
            if r != c:
                k = A[r][c] / A[c][c]
                A[r] = [a - k * q for a, q in zip(A[r], A[c])]
                b[r] -= k * b[c]
    return [b[i] / A[i][i] for i in range(n)]


def peval(c, x):
    return sum(ci * x ** i for i, ci in enumerate(c))


def analyse(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r["label"], []).append(r)
    # bracketed tare: each sample uses the mean of the most recent block of consecutive empty-box rows
    # (label "tare" or "E0-t*"), so slow drift of the stray C between pours cancels
    c0, block, prev = 0.0, [], None
    for r in rows:
        is_t = r["label"] == "tare" or r["label"].startswith("E0-")
        if is_t:
            block = block + [r["pF"]] if prev == r["label"] else [r["pF"]]
            c0 = mean_sd(block)[0]
            r["dC"] = 0.0
        else:
            r["dC"] = r["pF"] - c0 if block else None
        prev = r["label"]
    cal = [(r["dC"], r["M"], r["label"]) for r in rows if r["M"] is not None and r["dC"] is not None]
    levels = sorted({m for _, m, _ in cal})
    fits = {}
    for deg in (1, 2):
        if len(levels) > deg:
            c = polyfit([x for x, _, _ in cal], [m for _, m, _ in cal], deg)
            if c:
                ys = [m for _, m, _ in cal]
                ym = sum(ys) / len(ys)
                ss_res = sum((m - peval(c, x)) ** 2 for x, m, _ in cal)
                ss_tot = sum((m - ym) ** 2 for m in ys) or 1e-12
                # leave-one-bag-out: refit without a whole bag, predict that bag's mean
                lobo = {}
                if len(levels) > deg + 1:
                    for lv in levels:
                        tr = [(x, m) for x, m, _ in cal if m != lv]
                        cc = polyfit([x for x, _ in tr], [m for _, m in tr], deg)
                        xs = [x for x, m, _ in cal if m == lv]
                        if cc:
                            lobo[lv] = peval(cc, sum(xs) / len(xs)) - lv
                fits[deg] = {"c": c, "r2": 1 - ss_res / ss_tot, "lobo": lobo,
                             "rmse": math.sqrt(ss_res / len(cal))}
    return groups, c0, cal, fits


def render_table(groups, c0, cal, fits, label, m):
    out = []
    now = datetime.datetime.now().strftime("%H:%M:%S")
    out.append(f"\033[1mMOISTURE EXPERIMENT\033[0m  {now}   label: \033[1;33m{label}{'' if m is None else f' ({m} %)'}\033[0m")
    out.append(f"latest tare (empty box) = {c0:.3f} pF · ΔC uses the tare block measured just before each pour")
    out.append("")
    out.append(f"{'label':10s} {'M%':>5s} {'n':>3s} {'C mean':>8s} {'SD':>6s} {'ΔC':>8s} {'fit M':>7s} {'err':>6s}")
    best = fits.get(1)
    for lab, rs in groups.items():
        v = [r["pF"] for r in rs]
        mu, sd = mean_sd(v)
        mm = rs[0]["M"]
        dcs = [r["dC"] for r in rs if r.get("dC") is not None]
        dc = sum(dcs) / len(dcs) if dcs else float("nan")
        pred = peval(best["c"], dc) if best and mm is not None else None
        err = f"{pred - mm:+6.2f}" if pred is not None else ""
        out.append(f"{lab:10s} {'' if mm is None else f'{mm:5.1f}':>5s} {len(v):3d} {mu:8.3f} {sd:6.3f} {dc:8.3f} "
                   f"{'' if pred is None else f'{pred:7.2f}':>7s} {err:>6s}")
    out.append("")
    for deg, f in fits.items():
        c = f["c"]
        eq = f"M = {c[1]:.4f}·ΔC {c[0]:+.3f}" if deg == 1 else f"M = {c[2]:.5f}·ΔC² {c[1]:+.4f}·ΔC {c[0]:+.3f}"
        lobo = " ".join(f"{k:g}:{v:+.2f}" for k, v in f["lobo"].items())
        out.append(f"fit{deg}: {eq}  R² {f['r2']:.4f}  RMSE {f['rmse']:.3f} %MC" + (f"  leave-bag-out {lobo}" if lobo else ""))
    if not fits:
        out.append("fit: need ≥ 2 moisture levels")
    out.append("")
    out.append("label file: tools/.moist_label · csv: event/notes/moisture_data.csv · chart: event/notes/outputs/moisture_fit.html")
    return "\n".join(out)


def render_html(groups, c0, cal, fits):
    W, H, P = 640, 380, 50
    if cal:
        xs = [x for x, _, _ in cal]; ys = [m for _, m, _ in cal]
        x0, x1 = min(xs), max(xs); y0, y1 = min(ys), max(ys)
        dx = (x1 - x0) or 1; dy = (y1 - y0) or 1
        x0 -= dx * 0.1; x1 += dx * 0.1; y0 -= dy * 0.15; y1 += dy * 0.15
    else:
        x0, x1, y0, y1 = 0, 1, 0, 1
    sx = lambda x: P + (x - x0) / (x1 - x0) * (W - 2 * P)
    sy = lambda y: H - P - (y - y0) / (y1 - y0) * (H - 2 * P)
    colors = ["#2563eb", "#16a34a", "#dc2626", "#9333ea", "#ea580c"]
    lv = sorted({m for _, m, _ in cal})
    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;background:#fff">',
           f'<line x1="{P}" y1="{H-P}" x2="{W-P}" y2="{H-P}" stroke="#999"/><line x1="{P}" y1="{P}" x2="{P}" y2="{H-P}" stroke="#999"/>',
           f'<text x="{W/2}" y="{H-12}" text-anchor="middle" font-size="13">ΔC (pF) = C − C_empty</text>',
           f'<text x="14" y="{H/2}" text-anchor="middle" font-size="13" transform="rotate(-90 14 {H/2})">Moisture (%)</text>']
    for i in range(5):
        xv = x0 + (x1 - x0) * i / 4; yv = y0 + (y1 - y0) * i / 4
        svg.append(f'<text x="{sx(xv)}" y="{H-P+16}" text-anchor="middle" font-size="11">{xv:.2f}</text>')
        svg.append(f'<text x="{P-6}" y="{sy(yv)+4}" text-anchor="end" font-size="11">{yv:.1f}</text>')
    for deg, style in ((1, 'stroke="#111" stroke-width="2"'), (2, 'stroke="#dc2626" stroke-dasharray="5 4" stroke-width="1.5"')):
        if deg in fits:
            pts = " ".join(f"{sx(x0 + (x1-x0)*k/60):.1f},{sy(peval(fits[deg]['c'], x0 + (x1-x0)*k/60)):.1f}" for k in range(61))
            svg.append(f'<polyline fill="none" {style} points="{pts}"/>')
    for x, m, lab in cal:
        col = colors[lv.index(m) % len(colors)]
        svg.append(f'<circle cx="{sx(x):.1f}" cy="{sy(m):.1f}" r="4" fill="{col}" fill-opacity="0.75"><title>{lab} ΔC {x:.3f}</title></circle>')
    svg.append("</svg>")
    eqs = []
    for deg, f in fits.items():
        c = f["c"]
        eq = f"M = {c[1]:.4f}·ΔC {c[0]:+.3f}" if deg == 1 else f"M = {c[2]:.5f}·ΔC² {c[1]:+.4f}·ΔC {c[0]:+.3f}"
        lobo = ", ".join(f"{k:g} %: {v:+.2f}" for k, v in f["lobo"].items())
        eqs.append(f"<li><b>{'linear' if deg == 1 else 'quadratic'}</b> {eq} · R² {f['r2']:.4f} · RMSE {f['rmse']:.3f} %MC"
                   + (f" · leave-bag-out error {lobo}" if lobo else "") + "</li>")
    rows = []
    for lab, rs in groups.items():
        v = [r["pF"] for r in rs]; mu, sd = mean_sd(v)
        rows.append(f"<tr><td>{lab}</td><td>{'' if rs[0]['M'] is None else rs[0]['M']}</td><td>{len(v)}</td>"
                    f"<td>{mu:.3f}</td><td>{sd:.3f}</td><td>{sum(r['dC'] for r in rs if r.get('dC') is not None) / max(1, sum(1 for r in rs if r.get('dC') is not None)):.3f}</td></tr>")
    html = f"""<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="3">
<title>Moisture calibration</title><style>body{{font-family:-apple-system,sans-serif;margin:16px;color:#111}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:3px 8px;text-align:right}}</style></head><body>
<h3>Moisture calibration · TGR-23 · {datetime.datetime.now():%H:%M:%S}</h3>
<p>tare (empty box) = {c0:.3f} pF · black = linear, red dashed = quadratic</p>
{''.join(svg)}<ul>{''.join(eqs) or '<li>need ≥ 2 moisture levels</li>'}</ul>
<table><tr><th>label</th><th>M %</th><th>n</th><th>C mean pF</th><th>SD pF</th><th>ΔC pF</th></tr>{''.join(rows)}</table>
</body></html>"""
    os.makedirs(os.path.dirname(HTML), exist_ok=True)
    tmp = HTML + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, HTML)


def main():
    rows = load_csv()
    pos = os.path.getsize(LOG) if os.path.exists(LOG) else 0  # only new lines from now on
    last_label = None
    dirty = True
    while True:
        label, m = read_label()
        if (label, m) != last_label:
            last_label = (label, m); dirty = True
        try:
            size = os.path.getsize(LOG)
            if size < pos:  # serial monitor restarted and truncated the log
                pos = 0
            if size > pos:
                with open(LOG, "rb") as f:
                    f.seek(pos); chunk = f.read(); pos = f.tell()
                for line in chunk.decode("utf-8", "replace").splitlines():
                    mt = RAW.search(line); mp = PRESS.search(line)
                    if not (mt or mp):
                        continue
                    pf = float(mt.group(2)) if mt else float(mp.group(1))
                    row = {"time": line[:12], "label": label, "M": m, "pF": pf,
                           "T_us": mt.group(1) if mt else "", "source": "raw" if mt else "press"}
                    rows.append(row); append_csv(row); dirty = True
        except OSError:
            pass
        if dirty:
            groups, c0, cal, fits = analyse(rows)
            sys.stdout.write("\033[2J\033[H" + render_table(groups, c0, cal, fits, label, m) + "\n")
            sys.stdout.flush()
            render_html(groups, c0, cal, fits)
            dirty = False
        time.sleep(0.5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

"""Dependency-free, deterministic HTML/SVG diagnostic views for xirr_audit."""
from decimal import Decimal
from html import escape
import math
from xirr_audit import _parameters, _scaled_npv, audit, num

W, H = 900, 420
L, R, T, B = 105, 36, 60, 62
PW, PH = W-L-R, H-T-B

CSS = """
:root{--bg:#f4f7f9;--ink:#163049;--muted:#4b6578;--accent:#087569;--line:#c9d7de}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:2rem}
header{padding:1rem 0 2rem}
header p{max-width:72ch}
.eyebrow{font-size:.82rem;letter-spacing:.14em;font-weight:700;color:var(--accent)}
h1,h2{line-height:1.25}h1{font-size:clamp(1.8rem,5vw,3rem);margin:.3em 0}
h2{font-size:1.2rem;margin-top:0}
.status{font-weight:700;display:inline-block;border:1px solid #b3732a;background:#fff3df;color:#6c3907;padding:.3rem .8rem;border-radius:100px}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.75rem;margin-top:1rem}
.card,.panel{background:white;border:1px solid var(--line);border-radius:12px;padding:1.2rem;margin:0 0 1.2rem}
.card small{display:block;color:var(--muted)}.card strong{font-size:1.35rem;overflow-wrap:anywhere}
fieldset,table{border:0}
figure{margin:0}
svg{width:100%;height:auto;min-width:640px;background:white}
.chart{overflow:auto;text-align:center}
figcaption{color:var(--muted);font-size:.95rem;margin-top:.65rem}
.tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;text-align:left}
caption{text-align:left;font-weight:700;padding:.4rem 0}
th,td{padding:.65rem .55rem;border-bottom:1px solid #e3eaef;vertical-align:top}
th{background:#f4f7f9}td{overflow-wrap:anywhere}
tbody tr:nth-child(even){background:#f9fbfc}
.numeric{text-align:right;white-space:nowrap}
aside{border-left:4px solid #b3732a;background:#fff8e9;padding:.8rem 1.1rem;margin:1rem 0}
footer{color:var(--muted);font-size:.9rem}
code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.92em}
@media(max-width:640px){main{padding:1rem}.panel{padding:.8rem}}
"""


def _number(x):
    """Compact finite graph tick text."""
    return format(x, ".4g")


def _rate(rate, precision=5):
    # Decimal avoids float overflow when formatting unusually high rate bounds.
    return format(Decimal(str(rate))*100, f".{precision}g") + "%"


def _html(x):
    return escape(str(x), quote=True)


def _signed_log_npv(f, m):
    if f == 0:
        return 0.0
    z=math.log(abs(f))+m
    softplus=z+math.log1p(math.exp(-z)) if z>0 else math.log1p(math.exp(z))
    return math.copysign(softplus, f)


def _linear_npv(f, m):
    if f == 0:
        return 0.0
    z=math.log(abs(f))+m
    if z > 500:  # Conservative to leave headroom for axis arithmetic.
        return None
    return math.copysign(math.exp(z),f)


def _svg_open(title, desc, graph_id):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
            f'role="img" aria-labelledby="{graph_id}-title {graph_id}-desc" '
            f'font-family="system-ui,sans-serif" fill="#163049">'
            f'<title id="{graph_id}-title">{_html(title)}</title>'
            f'<desc id="{graph_id}-desc">{_html(desc)}</desc>'
            f'<rect width="{W}" height="{H}" fill="white" rx="10"/>'
            f'<text x="{L}" y="32" font-size="19" font-weight="700">{_html(title)}</text>')


def render_curve(data, diagnostic=None, focus=True):
    """Return standalone SVG. Focus plots normalized NPV where finite, full scan compressed."""
    d=diagnostic if diagnostic is not None else audit(data)
    _, _, _, pairs, low, high=_parameters(data)
    overall_lo,overall_hi=math.log1p(low),math.log1p(high)
    detections=d["root_detections"]
    root_ts=[math.log1p(row["rate"]) for row in detections]
    lo,hi=overall_lo,overall_hi
    if focus and root_ts:
        spread=max(root_ts)-min(root_ts)
        padding=max(.08,spread*.35)
        lo=max(lo,min(root_ts)-padding)
        hi=min(hi,max(root_ts)+padding)
        if hi<=lo:
            lo,hi=overall_lo,overall_hi
    # Evenly spaced in t = log(1+r), including all found roots and bracket endpoints.
    ts=[lo+(hi-lo)*i/400 for i in range(401)]
    ts += [t for t in root_ts if lo<=t<=hi]
    ts=sorted(set(ts))
    # At most the full range and 400+root samples are displayed. The solver uses 1600.
    linear=[_linear_npv(*_scaled_npv(pairs,t)) for t in ts]
    use_linear=focus and all(v is not None for v in linear)
    ys=linear if use_linear else [_signed_log_npv(*_scaled_npv(pairs,t)) for t in ts]
    unit="NPV / largest absolute net flow" if use_linear else "sign(NPV) × ln(1+|NPV/scale|)"
    ymin,ymax=min(ys+[0]),max(ys+[0])
    pad=max((ymax-ymin)*.08,1e-16)
    ymin-=pad;ymax+=pad
    x=lambda t:L+PW*(t-lo)/(hi-lo)
    y=lambda z:T+PH*(ymax-z)/(ymax-ymin)
    title="Root neighborhood · NPV curve" if focus and root_ts else "Full search · NPV curve"
    graph_id="root-curve" if focus else "full-curve"
    desc=(f"NPV curve plotted against log(1+rate) horizontal coordinate. "
          f"{unit} vertical scale; {len(root_ts)} candidate roots. "
          "Shaded regions are initial sign-change brackets; dashed lines mark candidate roots. "
          "The HTML report has an accessible numeric bracket table.")
    out=[_svg_open(title,desc,graph_id)]
    for i in range(6):
        t=lo+(hi-lo)*i/5
        xx=x(t)
        out.append(f'<line x1="{xx:.2f}" y1="{T}" x2="{xx:.2f}" y2="{T+PH}" stroke="#e4edf0"/>')
        out.append(f'<text x="{xx:.2f}" y="{T+PH+21}" font-size="11" text-anchor="middle">{_html(_rate(math.expm1(t),4))}</text>')
    for i in range(5):
        z=ymin+(ymax-ymin)*i/4
        yy=y(z)
        out.append(f'<line x1="{L}" y1="{yy:.2f}" x2="{L+PW}" y2="{yy:.2f}" stroke="#e4edf0"/>')
        out.append(f'<text x="{L-9}" y="{yy+4:.2f}" font-size="11" text-anchor="end">{_html(_number(z))}</text>')
    for row in detections:
        ba=max(lo,math.log1p(row["initial_bracket_low"]))
        bb=min(hi,math.log1p(row["initial_bracket_high"]))
        if ba<bb:
            out.append(f'<rect x="{x(ba):.3f}" y="{T}" width="{x(bb)-x(ba):.3f}" height="{PH}" fill="#f3bd62" opacity=".38"/>')
    out.append(f'<line x1="{L}" y1="{y(0):.3f}" x2="{L+PW}" y2="{y(0):.3f}" stroke="#596e7d" stroke-width="1.6"/>')
    points=" ".join(f"{x(t):.2f},{y(v):.2f}" for t,v in zip(ts,ys))
    out.append(f'<polyline points="{points}" fill="none" stroke="#087569" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
    for k,(row,t) in enumerate(zip(detections,root_ts),1):
        if not lo<=t<=hi:
            continue
        xx=x(t)
        out.append(f'<line x1="{xx:.3f}" y1="{T}" x2="{xx:.3f}" y2="{T+PH}" stroke="#b36919" stroke-width="1.4" stroke-dasharray="5 4"/>')
        out.append(f'<circle cx="{xx:.3f}" cy="{y(0):.3f}" r="5" fill="#b36919" stroke="white" stroke-width="1.4"/>')
        if k<=12:
            anchor="end" if xx>L+PW-55 else "start"
            label_x=xx-6 if anchor=="end" else xx+6
            out.append(f'<text x="{label_x:.2f}" y="{T+16+(k%2)*14}" text-anchor="{anchor}" font-size="11" font-weight="700" fill="#864602">R{k} · {_html(_rate(row["rate"],6))}</text>')
    out.append(f'<rect x="{L}" y="{T}" width="{PW}" height="{PH}" fill="none" stroke="#a9bdc6"/>')
    out.append(f'<text x="{L+PW/2}" y="{H-12}" font-size="12" text-anchor="middle">Rate (%) · log(1+r) spacing</text>')
    out.append(f'<text transform="translate(20 {T+PH/2}) rotate(-90)" text-anchor="middle" font-size="12">{_html(unit)}</text>')
    out.append("</svg>")
    return "".join(out)


def render_timeline(data, diagnostic=None):
    d=diagnostic if diagnostic is not None else audit(data)
    flows,_,scale,_,_,_=_parameters(data)
    graph_id="cashflow-timeline"
    out=[_svg_open("Netted cashflow timeline",
                   "Dated cashflows; bar height is proportionate to the largest absolute net cashflow. Positive amounts extend up, negative amounts down. The numeric table follows.", graph_id)]
    middle=T+PH/2
    out.append(f'<line x1="{L}" y1="{middle}" x2="{L+PW}" y2="{middle}" stroke="#7c99a5"/>')
    daterange=(flows[-1][0]-flows[0][0]).days
    xs=[L+30+(PW-60)*(when-flows[0][0]).days/daterange for when,_ in flows]
    count=len(flows)
    bar_width=min(48,max(1,(PW-60)/(count*2)))
    for k,((when,amount),xx) in enumerate(zip(flows,xs)):
        frac=float(amount/scale)
        yy=middle-(PH/2-25)*frac
        top=min(yy,middle)
        height=max(0.6,abs(middle-yy))
        color="#087569" if frac>0 else "#ac5318"
        out.append(f'<rect x="{xx-bar_width/2:.2f}" y="{top:.2f}" width="{bar_width:.2f}" height="{height:.2f}" rx="2" fill="{color}"><title>{_html(when.isoformat())}, {_html(amount)}</title></rect>')
        if count<=10:
            label_y=top-6 if frac>0 else top+height+14
            out.append(f'<text x="{xx:.2f}" y="{label_y:.2f}" text-anchor="middle" font-size="12" fill="{color}">{_html(format(amount,".6g"))}</text>')
    tick_ids=sorted(set(round(i*(count-1)/(min(count,6)-1)) for i in range(min(count,6)))) if count>1 else [0]
    for i in tick_ids:
        xx=xs[i];when=flows[i][0]
        anchor="start" if i==0 else "end" if i==count-1 else "middle"
        out.append(f'<text x="{xx:.2f}" y="{T+PH+25}" text-anchor="{anchor}" font-size="11">{when.isoformat()}</text>')
    out.append(f'<text x="{L-9}" y="{T+PH/2+4}" text-anchor="end" font-size="11">0</text>')
    out.append(f'<text transform="translate(20 {T+PH/2}) rotate(-90)" text-anchor="middle" font-size="12">Cashflow relative to largest absolute net flow</text>')
    out.append(f'<text x="{L+PW/2}" y="{H-12}" text-anchor="middle" font-size="12">Calendar date · bars plotted by elapsed days</text></svg>')
    return "".join(out)


def _table(caption, headers, rows):
    head="".join(f'<th scope="col">{_html(h)}</th>' for h in headers)
    body="".join("<tr>"+"".join(f"<td>{_html(v)}</td>" for v in row)+"</tr>" for row in rows)
    return f'<div class="tablewrap"><table><caption>{_html(caption)}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render_report(data, title="Cashflow XIRR audit"):
    """Return offline UTF-8 HTML, escaped user text, no scripts or network calls."""
    d=audit(data)
    s=d["summary"]
    descriptions={"ambiguous": "Multiple candidate IRRs found",
                  "one_root_found": "One candidate IRR found",
                  "no_root_found": "No candidate root found"}
    desc=descriptions[s["status"]]
    root_rows=[]
    for i,r in enumerate(d["root_detections"],1):
        root_rows.append((f"R{i}",_rate(r["rate"],10),_rate(r["initial_bracket_low"],10),
                          _rate(r["initial_bracket_high"],10),r["method"],format(r["scaled_residual"],".5g")))
    cards=[
        ("Candidate roots",len(s["roots"])), ("Cashflow sign changes",s["cashflow_sign_changes"]),
        ("Netted dates",s["netted_date_count"]), ("Search intervals",s["grid_intervals"]),
        ("Minimum rate",_rate(s["min_rate"])),("Maximum rate",_rate(s["max_rate"])),
    ]
    metrics="".join(f'<div class="card"><small>{_html(k)}</small><strong>{_html(v)}</strong></div>' for k,v in cards)
    net_rows=[(r["date"],r["amount"]) for r in d["netted_cashflows"]]
    source_rows=[(r["date"],r["amount"],r["label"]) for r in d["source_cashflows"]]
    detail=(f"Found {len(s['roots'])} candidate roots in the selected range. "
            "IRR alone cannot choose between multiple valid discount rates. Compare assumptions "
            "and use independent criteria rather than interpreting a candidate automatically as an outcome. "
            "No candidate found is not proof that no root exists.")
    primary = render_curve(data,d,True) if s["roots"] else render_curve(data,d,False)
    extra=('<section class="panel" aria-labelledby="fullheading"><h2 id="fullheading">4. Entire search range</h2>'
           '<figure><div class="chart">'+render_curve(data,d,False)+'</div><figcaption>Signed-log compression preserves the zero crossing while keeping large NPV magnitudes visible. This is not a linear NPV axis.</figcaption></figure></section>') if s["roots"] else ""
    table=_table("Candidate roots and initial brackets",("Root","Rate","Lower bound","Upper bound","Detection","Scaled residual"),root_rows) if root_rows else "<p>No candidate roots were detected. Review bounds, cashflow signs and search limitations.</p>"
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">'
            f'<title>{_html(title)}</title><style>{CSS}</style></head><body><main>'
            f'<header><p class="eyebrow">XIRR AUDIT / OFFLINE</p><h1>{_html(title)}</h1>'
            f'<p class="status">{_html(desc)}</p><p>{_html(detail)}</p>'
            f'<div class="metrics">{metrics}</div></header>'
            '<section class="panel" aria-labelledby="curveheading"><h2 id="curveheading">1. Inspect the NPV curve</h2>'
            '<figure><div class="chart">'+primary+'</div><figcaption>Orange bands show initial sign-change brackets; dashed lines and dots locate candidate roots. '
            'The dashed line at a near-zero grid sample does not establish a sign change. '
            f'Normalization scale = {_html(d["normalization_scale"])} input currency units. Rate axes are evenly spaced in log(1+r), not linear percentages.'
            '</figcaption></figure></section>'
            '<section class="panel" aria-labelledby="rootsheading"><h2 id="rootsheading">2. Check the numerical evidence</h2>'
            +table+f'<aside><strong>Important:</strong> {_html(s["warning"])} '
            'Residuals are evaluated on a positive-scaled NPV function, not raw currency units. The 400-interval display samples are fewer than the solver’s 1,600-interval search.</aside></section>'
            '<section class="panel" aria-labelledby="timelineheading"><h2 id="timelineheading">3. Follow the cashflows</h2>'
            '<figure><div class="chart">'+render_timeline(data,d)+'</div><figcaption>Same-day rows are netted before solving. Orange = outflow, teal = inflow.</figcaption></figure>'
            +_table("Netted nonzero cashflows",("Date","Amount"),net_rows)
            +_table("Original source rows (before sorting and netting)",("Date","Amount","Label"),source_rows)
            +'</section>'+extra+
            '<section class="panel"><h2>Method and limitations</h2><p>NPV(r) = ∑ amount / (1+r)^((date−first nonzero net flow date)/365). '
            'Search coordinate t = log(1+r); bounded grid with sign-change bisection; near-zero samples are candidates only. '
            'Each search evaluation factors out the largest power of e to avoid unstable exponential magnitudes. '
            'Floating-point root search and Decimal input netting under the active 28-digit context do not establish mathematically certified global roots.</p>'
            '<p>Every amount must already use a common currency. Dates are calendar dates. Repeated, very close or outside-range roots can be missed. '
            'The report uses local supplied cashflows only and contains no external requests, analytics, scripts or downloads.</p></section>'
            '<footer>Original open-source audit utility. Numerical engineering example, not investment, legal or tax advice.</footer></main></body></html>\n')

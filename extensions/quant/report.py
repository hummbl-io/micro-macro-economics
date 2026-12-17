"""Self-contained HTML. Native radio buttons and disclosure elements work offline."""

from html import escape


STYLE = """
*{box-sizing:border-box}
:root{--ink:#142d30;--muted:#4e666a;--teal:#006b60;--line:#d7e2de;--rust:#a13d1d}
body{margin:0;background:#f3f6f3;color:var(--ink);font:16px/1.48 system-ui,sans-serif}
main,header>div{max-width:1130px;margin:auto;padding:0 26px}
header{background:#103538;color:white}header>div,.row{display:flex;gap:16px;align-items:center;
justify-content:space-between;flex-wrap:wrap}header>div{padding-block:15px}
.brand{font-size:21px;font-weight:700;letter-spacing:-.6px}.brand span{color:#99eacd}
.badge,small,.eyebrow{font-size:12px;font-weight:700;letter-spacing:1.35px;text-transform:uppercase}
.badge{border:1px solid #6e928d;border-radius:6px;padding:5px 10px;color:#d2fff2}
main{padding-bottom:50px}.eyebrow{margin:28px 0 4px;color:var(--teal)}
h1{font-size:clamp(30px,4.2vw,46px);letter-spacing:-1.6px;line-height:1.12;margin:0 0 10px}
h2{font-size:23px;letter-spacing:-.65px;line-height:1.22;margin:26px 0 14px}
h3{font-size:18px;margin:0 0 6px}p{color:var(--muted);margin:6px 0 15px}
small{color:var(--muted);letter-spacing:.6px}.box,details,.metrics{background:white;
border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:14px 0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;text-align:right;white-space:nowrap;
font-variant-numeric:tabular-nums;font-size:15px}
th,td{padding:12px 16px;border-bottom:1px solid var(--line)}
th{background:#e9efeb;font-size:12px;color:#425f60}tr:last-child td{border:0}
th:first-child,td:first-child{text-align:left}td:first-child{font-weight:600}
.good{color:var(--teal);font-weight:650}.warn{color:var(--rust);font-weight:650}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:var(--line)}
.metrics>div{background:white;padding:16px}.metrics b{display:block;font-size:clamp(20px,2.3vw,29px);
letter-spacing:-.7px;overflow-wrap:anywhere}.metrics span,.note{font-size:14px;color:var(--muted)}
.pad,summary{padding:17px 20px}.pair{display:grid;grid-template-columns:1.6fr 1fr;gap:18px}
.pair>div{min-width:0}
summary{cursor:pointer;font-weight:600}summary:hover{background:#e9efeb}
dl{margin:0}.item{display:flex;justify-content:space-between;gap:10px;border-bottom:1px solid var(--line);
font-size:14px;padding:6px 0}.item:last-child{border:0;font-weight:700}dd{margin:0;font-variant-numeric:tabular-nums}
input{position:absolute;opacity:0;width:1px;height:1px}
label{cursor:pointer;display:inline-block;font-weight:600;padding:8px 14px;font-size:14px;
background:white;border:1px solid #becfc9;border-radius:22px;margin:0 7px 6px 0}
input:focus-visible+label,summary:focus-visible{outline:3px solid #a66a08;outline-offset:2px}
input:checked+label{background:var(--teal);color:white;border-color:var(--teal)}
.panel{display:none}.panel p{margin-top:6px}svg{display:block;width:100%}
.callout{background:#e0efe9;border-left:4px solid var(--teal);padding:14px 18px;margin:17px 0}
.callout p{margin:4px 0 0}footer{border-top:1px solid var(--line);margin-top:24px;padding-top:16px}
@media(max-width:780px){.pair{grid-template-columns:1fr}.metrics{grid-template-columns:1fr 1fr}
main,header>div{padding-inline:15px}.pad,.metrics>div{padding:12px}td,th{padding:10px}
.badge{font-size:10px}header>div{gap:6px}.plot{font-size:15px}}
@media print{body{background:white}.panel{display:block!important;break-before:page}
label{display:none}.box,.metrics{break-inside:avoid}.scroll{overflow:visible}th,td{padding:5px;font-size:10px}}
"""


def usd(cents):
    major, minor = divmod(abs(cents), 100)
    return ("−" if cents < 0 else "") + f"${major:,}.{minor:02d}"


def _metered(value):
    if value is None:
        return "Unknown"
    if value % 10000 == 0:
        return usd(value // 10000)
    return f"${value // 1000000:,}.{value % 1000000:06d}"


def _table(headings, rows):
    header = "".join(f'<th scope="col">{cell}</th>' for cell in headings)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return (f'<div class="scroll" tabindex="0"><table><thead><tr>{header}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def _metrics(rows):
    return '<div class="metrics">' + "".join(
        f'<div><small>{key}</small><b>{value}</b><span>{detail}</span></div>'
        for key, value, detail in rows) + '</div>'


def _review(r):
    n, cited = r["completed_effects"], r["used_effects"]
    timed, costed = r["measured_effects"], r["known_cost_effects"]
    saved = r["net_minutes_saved"]
    cards = _metrics([
        ("Completed", n, "Distinct results"),
        ("Cited use", f"{cited} / {n}", f"{n - cited} with unknown use"),
        ("Net time saved", "Unknown" if saved is None else f"{saved:,} min", f"{timed} measured"),
        ("Metered spend", _metered(r["known_cost_usd_micros"]), f"{costed} of {n} costs known"),
    ])
    who = (f'{r["cited_beneficiaries"]} distinct aliases appear in downstream records.'
           if cited else "No downstream record identifies a beneficiary yet.")
    return f"""
    <div class="eyebrow">Outcome review &nbsp; / &nbsp; Observed evidence</div>
    <h1>What did the work change?</h1>
    <p>This review covers completed results and independently supplied records of their use.</p>
    {cards}
    <div class="callout"><strong>Who benefited?</strong><p>{who}
    Missing evidence leaves the impact unknown. Financial return remains unmeasured.</p></div>
    <h2>How to close the gaps</h2>
    <div class="box pad">
    <h3>1 &nbsp; Record a use</h3>
    <p>Have the person using a result cite the downstream task or decision and supply a private
    beneficiary alias. Keep the evidence under separate control from the worker.</p>
    <h3>2 &nbsp; Measure the difference</h3>
    <p>Compare a similar task without the result against hands-on time with it. Subtract review
    and rework too. Keep losses as negative minutes. {n - timed} results lack a time comparison.</p>
    <h3>3 &nbsp; Check the full cost</h3>
    <p>Metered charges include settled attempts for covered results. Account separately for
    equipment, power and human time before deciding how much to fund.</p></div>
    <footer class="note">Private aggregate · No identifiers shown · The reader checks record
    consistency. Evidence authorship requires independent verification.</footer>"""


def _chart(case, reserve):
    points = [case["weeks"][0]["opening_cents"]] + [w["closing_cents"] for w in case["weeks"]]
    floor, ceiling = min(0, *points), max(1, reserve, *points)

    def y(value):
        return 193 - (value - floor) * 165 / (ceiling - floor)

    line = " ".join(f"{99 + 39*i},{y(v):.2f}" for i, v in enumerate(points))
    ticks = "".join(f'<text x="{99+39*i}" y="217" text-anchor="middle">{v}</text>'
                    for i, v in [(0, "Start"), (3, "W3"), (6, "W6"), (9, "W9"), (13, "W13")])
    grid = "".join(f'<path d="M99 {y(v)}h507" stroke="#d7e2de"/>'
                   f'<text x="90" y="{y(v)+5}" text-anchor="end">{usd(v)}</text>'
                   for v in [ceiling, (ceiling + floor)//2, floor])
    return f"""<div class="scroll"><svg class="plot" viewBox="0 0 630 228" role="img"
      aria-label="Closing cash by week. The dashed line marks the reserve. Values in weekly table."
      font-size="13" fill="#4e666a">
      {grid}{ticks}<polygon points="99,193 {line} 606,193" fill="#00836d" fill-opacity=".09"/>
      <path d="M99 {y(reserve)}h507" stroke="#ae541b" stroke-width="2" stroke-dasharray="5 5"/>
      <polyline points="{line}" fill="none" stroke="#007767" stroke-linejoin="round" stroke-width="3.5"/>
      <circle cx="606" cy="{y(points[-1])}" r="5" fill="#007767"/></svg></div>"""


def _reserve(case):
    week = case["first_breach_week"]
    if week is None:
        return '<span class="good">Held</span>'
    when = f"Week {week}" if week else "At opening"
    return f'<span class="warn">{when}</span>'


def _panel(case, reserve, index):
    totals, first = case["totals"], case["weeks"][0]
    extra = first["extra_units_if_cap_removed"]
    if case["metered_unit_cents"]:
        cap = usd(first["saturation_cap_cents"])
        funding = (f"With other constraints fixed, a {cap} cap covers all feasible units in week 1. "
                   f"That raises deliveries from {first['units']} to {first['units'] + extra}." if extra else
                   f"All feasible units in week 1 cost {cap} in metered charges. "
                   "A higher cap alone adds no deliveries.")
    else:
        funding = "This route has no metered charge. A higher spending cap alone adds no deliveries."
    binding = escape(" + ".join(first["binding"]))
    gap = case["reserve_gap_cents"]
    risk = (f'Largest observed reserve gap is {usd(gap)}. Rerun with a different opening balance '
            'to test funding needs.' if gap else 'The cash reserve holds throughout this scenario.')
    items = [
        ("Opening cash", first["opening_cents"]), ("Prior receipts", totals["prior_receipts_cents"]),
        ("New collections", totals["collected_cents"]), ("Required payments", -totals["required_cents"]),
        ("Direct delivery", -totals["direct_cents"]), ("Metered service", -totals["metered_cents"]),
        ("Closing cash", case["closing_cents"]),
    ]
    bridge = "".join(f'<div class="item"><dt>{k}</dt><dd>{usd(v)}</dd></div>' for k, v in items)
    metrics = _metrics([
        ("Contribution", usd(case["unit_contribution_cents"]), "Per unit before fixed costs"),
        ("Break-even", case["recurring_break_even_units"] if case["recurring_break_even_units"]
         is not None else "No margin", "Units per week · recurring"),
        ("Review", f'{totals["review_minutes"]:,} min', "Over 13 weeks"),
        ("Uncollected", usd(case["uncollected_cents"]), "New invoices still open"),
    ])
    table = _table(["Week ending", "Units", "Unfilled", "Billed", "Collected", "Low", "Close", "Limit"],
                   [(w["ends"], w["units"], w["unfilled"], usd(w["billed_cents"]),
                     usd(w["collected_cents"]), usd(w["low_cents"]), usd(w["closing_cents"]),
                     escape(" + ".join(w["binding"]))) for w in case["weeks"]])
    return f"""<section class="panel" id="panel{index}">
      <h3>{escape(case["name"])}</h3><p>{escape(case["assumption"])}</p>
      <div class="callout"><strong>Week 1 limit · {binding}</strong><p>{funding} {risk}</p></div>
      <div class="box pair pad"><div><h3>Weekly closing cash</h3>
      <div class="note">Dashed line marks the {usd(reserve)} reserve</div>{_chart(case, reserve)}</div>
      <div><h3>Where the money goes</h3><dl>{bridge}</dl></div></div>
      {metrics}
      <p class="note">At {usd(case["price_cents"])} each, projected weekly demand is
      {case["weekly_demand"]} units. Equipment can handle {case["machine_capacity"]} and reviewers
      can handle {case["review_capacity"]}. Each unit costs {usd(case["direct_unit_cents"])} in
      direct inputs plus {usd(case["metered_unit_cents"])} in metered service.
      Collections lag by {case["collection_weeks"]} weeks.</p>
      <details><summary>Weekly ledger and limits</summary>{table}</details></section>"""


def _indexes(indexes):
    rows = []
    for name, item in indexes.items():
        latest, score = item["latest"], item["score"]
        errors = ["—" if score[k] is None else f'{score[k]:.2f}' for k in ("mae", "naive_mae")]
        rows.append((name.capitalize(), item["anchor"], f'{latest["value"]:g}', latest["period"],
                     latest["available_on"], score["n"], *errors, escape(latest["source"])))
    table = _table(["Series", "Anchor", "Index", "Period", "Released", "Tests", "3-period MAE*",
                    "Last value MAE*", "Source"], rows)
    return f"""<h2>Economic conditions</h2>
      <div class="box">{table}</div>
      <p class="note">* Mean absolute error in index points for the trailing three observations versus
      repeating the last observation. Lower is better. Each test uses the first release of the next
      period that advances the series. The scenarios use known index levels, never these forecasts.
      Small samples give limited evidence.</p>"""


def _projection(r):
    cases = r["scenarios"]
    authorized = r["weekly_authorized_units"]
    work = f"Authorized volume is capped at {authorized} units per week."
    source = ("Assumed opening cash" if r["opening_source"] == "assumption" else
              f'Ledger opening · {r["unclassified_count"]} unclassified movements · Bank check outstanding')
    comparison = _table(
        ["Scenario", "Cap / week", "Units", "Metered", "Lowest cash", "Closing cash", "Reserve"],
        [(escape(c["name"]), usd(c["weekly_metered_cap_cents"]), c["totals"]["units"],
          usd(c["totals"]["metered_cents"]), usd(c["low_cents"]), usd(c["closing_cents"]),
          _reserve(c)) for c in cases])
    controls, panels = [], []
    for i, case in enumerate(cases):
        checked = " checked" if i == 0 else ""
        controls.append(f'<input type="radio" name="case" id="s{i}" aria-controls="panel{i}"{checked}>'
                        f'<label for="s{i}">{escape(case["name"])}</label>')
        panels.append(_panel(case, r["reserve_cents"], i))
    return f"""
    <div class="eyebrow">13-week comparison &nbsp; / &nbsp; As of {r["cutoff"]} &nbsp; / &nbsp; USD</div>
    <h1>{escape(r["offer"])}</h1>
    <p>Intended beneficiary &nbsp;·&nbsp; {escape(r["beneficiary"])}</p>
    <p class="note">{source} &nbsp; {usd(r["opening_cash_cents"])} &nbsp; · &nbsp;
    Reserve {usd(r["reserve_cents"])} &nbsp; · &nbsp; Weekly overhead {usd(r["weekly_fixed_cents"])}
    &nbsp; · &nbsp; Weekly owner pay {usd(r["weekly_owner_pay_cents"])}</p>
    <div class="box">{comparison}</div>
    <p class="note">Units are delivered over 13 weeks. Reserve shows the first shortfall,
    including dips before collection. A cap limits metered spending only. {work}</p>
    <h2>What limits delivery?</h2>
    <div>{''.join(controls)}<div class="panels">{''.join(panels)}</div></div>
    {_indexes(r["indexes"])}
    <footer class="note">Scenario analysis · Assumed demand, prices and settlement times.
    Unfilled demand expires weekly. Required payments include fixed costs, owner pay, setup
    and existing commitments. A negative balance represents uncovered obligations.
    No spending or execution is authorized by this report.</footer>"""


def render(report):
    tag = {"synthetic": "Synthetic example", "planning": "Private assumptions",
           "observed": "Private observations"}[report["kind"]]
    switches = "".join(f"#s{i}:checked~.panels #panel{i}{{display:block}}"
                       for i in range(len(report.get("scenarios", []))))
    body = _review(report) if report["kind"] == "observed" else _projection(report)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Quant · {tag}</title><style>{STYLE}{switches}</style></head>
    <body><header><div><div class="brand">Quant <span>/</span> Economics</div>
    <div class="badge">{tag}</div></div></header><main>{body}</main></body></html>"""

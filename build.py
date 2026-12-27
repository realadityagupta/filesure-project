"""Builds index.html from filings.json (never edited) and corrections.json.

Run: python3 build.py
"""
import json
import re
import sys
from datetime import date
from html import escape
from pathlib import Path
from string import Template

HERE = Path(__file__).parent
PER_LAKH = {"rupees": 1 / 100000, "lakhs": 1, "crores": 100}
LABELS = {"certain": "Certain", "assumption": "Our assumption", "unknown": "Still unknown"}
WORDS = "zero one two three four five six seven eight nine ten".split()


ICONS = {"Incorporation": "start", "Share allotment": "shares", "Loan registered": "bank", "Loan repaid": "bank",
         "Director left": "leave", "Director joined": "join", "Annual return": "people"}


def icon(name):
    return f'<svg class="ic" aria-hidden="true"><use href="#i-{name}"/></svg>'


def line(name, text):
    return f'<p class="ev {name}">{icon(name)}<span>{text}</span></p>'


def parse_date(s):
    m = re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", s)
    return date(int(m[3]), int(m[2]), int(m[1])) if m else date.fromisoformat(s)


def fy_name(start):
    return f"{start}-{(start + 1) % 100:02d}"


def fy_of(d):
    """Indian financial year: April to March."""
    return fy_name(d.year if d.month >= 4 else d.year - 1)


def num(x, places):
    s = f"{abs(x):.{places}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return ("−" if x < 0 else "") + s


def money(lakh):
    a = abs(lakh)
    return f"₹{num(a / 100, 2)}&nbsp;crore" if a >= 100 else f"₹{num(a, 2 if a < 10 else 1)}&nbsp;lakh"


def word(n):
    return WORDS[n] if n < len(WORDS) else str(n)


def check_name(s):
    """IDs and keys go straight into the page's HTML, so allow only safe characters."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", s):
        sys.exit(f"{s!r} is not a valid ID or key. Use only letters, numbers, - and _.")


def load():
    filings = json.loads((HERE / "filings.json").read_text(encoding="utf-8"))
    notes = json.loads((HERE / "corrections.json").read_text(encoding="utf-8"))["corrections"]
    by_filing = {(n["action"], n.get("filing")): n for n in notes}

    for name in [f["id"] for f in filings["filings"]] + [n["key"] for n in notes]:
        check_name(name)

    rows, seen = [], {}
    for f in filings["filings"]:
        f = dict(f, date=parse_date(f["filed"]))
        content = {k: v for k, v in f.items() if k != "filed"}
        if f["id"] in seen:
            if ("drop_duplicate", f["id"]) not in by_filing:
                sys.exit(f"{f['id']} appears twice and corrections.json does not say what to do.")
            if content != seen[f["id"]]:
                sys.exit(f"{f['id']} appears twice with different details, so it is not a plain duplicate.")
            continue
        seen[f["id"]] = content
        if ("superseded_by", f["id"]) in by_filing:
            continue
        f["date_unclear"] = ("date_unclear", f["id"]) in by_filing
        if f["form"] == "Accounts":
            fix = by_filing.get(("set_unit", f["id"]))
            scale = PER_LAKH[fix["unit"] if fix else f["unit"]]
            f["as_filed"] = {k: f[k] * PER_LAKH[f["unit"]] for k in ("revenue", "profit")}
            f["revenue"] *= scale
            f["profit"] *= scale
            f["assumed"] = bool(fix)
        rows.append(f)

    accounts = {}
    for f in rows:
        if f["form"] == "Accounts":
            if f["financial_year"] in accounts:
                sys.exit(f"Two sets of accounts for {f['financial_year']}; pick one in corrections.json.")
            accounts[f["financial_year"]] = f
    starts = [int(y[:4]) for y in accounts]
    years = [fy_name(y) for y in range(min(starts), max(starts) + 1)]
    return filings["company"], filings["filings"], rows, accounts, years, notes


def note_links(notes, year, field):
    return "".join(
        f'<a class="note" href="#{n["key"]}" aria-label="Note {i}: {escape(n["title"])}">{i}</a>'
        for i, n in enumerate(notes, 1) if year in n[field])


def chart(key, years, accounts, notes, divisor, places, as_filed=False):
    # Both views share one scale, so switching between them is a fair comparison.
    every = [v / divisor for a in accounts.values() for v in (a[key], a["as_filed"][key])]
    lo, hi = min(0, *every), max(0, *every)
    span = hi - lo
    zero = -lo / span * 100
    items = []
    for y in years:
        links = note_links(notes, y, "chart_years")
        if y not in accounts:
            bar, val, cls = "", '<span class="none">No accounts in file</span>', "gap"
            pos = f"--s:{zero:.2f}%;--l:0%;--top:{zero / 100 + 0.43:.4f}"
        else:
            a = accounts[y]
            v = (a["as_filed"] if as_filed else a)[key] / divisor
            length = abs(v) / span * 100
            start = zero if v >= 0 else zero - length
            cls = "neg" if v < 0 else "pos"
            if a["assumed"] and not as_filed:
                cls += " assumed"
            pos = f"--s:{start:.2f}%;--l:{length:.2f}%;--top:{max(start + length, zero) / 100:.4f}"
            bar = '<i class="bar"></i>'
            val = num(v, places if abs(v) >= 1 else 2)
        items.append(
            f'<li class="{cls}" style="{pos}"><span class="yr">{y}{links}</span>'
            f'<span class="track">{bar}</span><span class="val">{val}</span></li>')
    view = "filed" if as_filed else "corrected"
    return f'<ol class="chart" data-view="{view}"{" hidden" if as_filed else ""} style="--z:{zero:.2f}%;--n:{len(years)}">' + "".join(items) + "</ol>"


def both_charts(*args):
    changed = any(a["assumed"] for a in args[2].values())
    return chart(*args) + (chart(*args, as_filed=True) if changed else "")


def switch(accounts, years):
    changed = [y for y in years if y in accounts and accounts[y]["assumed"]]
    if not changed:
        return ""
    parts = []
    for y in changed:
        i, filed = years.index(y), accounts[y]["as_filed"]["revenue"]
        s = f"{y} sales are {money(filed)}"
        prev = accounts.get(years[i - 1]) if i else None
        after = accounts.get(years[i + 1]) if i + 1 < len(years) else None
        if prev:
            r = filed / prev["as_filed"]["revenue"]
            s += f", {'up' if r >= 1 else 'down'} {abs(r - 1) * 100:.0f}% on the year before"
        if after:
            s += f". The next year they are {money(after['as_filed']['revenue'])}"
        parts.append(s + ".")
    names = " and ".join(changed)
    return (
        '<fieldset class="switch" hidden><legend>Show the figures</legend>'
        '<label><input type="radio" name="view" value="corrected" checked><span>Corrected</span></label>'
        '<label><input type="radio" name="view" value="filed"><span>As filed</span></label></fieldset>'
        '<div class="viewnote" aria-live="polite">'
        f'<p data-view="corrected">{names} is shown with our correction. Switch to “As filed” to see why we made it.</p>'
        f'<p data-view="filed" hidden>As filed, {" ".join(parts)} Only {names} differs between the two views.</p></div>')


def link_ids(text):
    return re.sub(r"\bS\d{4}\b", r'<a href="#\g<0>">\g<0></a>', escape(text))


def original_filings(raw, notes):
    """Every record in file order, with its fields and values untouched."""
    out, count = [], {}
    for f in raw:
        count[f["id"]] = count.get(f["id"], 0) + 1
        anchor = f["id"] + (f"-{count[f['id']]}" if count[f["id"]] > 1 else "")
        fields = "".join(
            f"<div><dt>{escape(k)}</dt><dd>{escape(', '.join(v) if isinstance(v, list) else str(v))}</dd></div>"
            for k, v in f.items() if k not in ("id", "form") and v is not None)
        links = "".join(
            f'<a class="note" href="#{n["key"]}" aria-label="Note {i}: {escape(n["title"])}">{i}</a>'
            for i, n in enumerate(notes, 1)
            if f["id"] in (n.get("filing"), n.get("by")) or f["id"] in n["filed"])
        out.append(f'<li id="{anchor}"><p class="rec"><b>{f["id"]}</b> {escape(f["form"])}{links}</p><dl>{fields}</dl></li>')
    return "\n".join(out)


def result_sentence(y, years, accounts):
    a = accounts.get(y)
    if not a:
        return "There are no accounts in the file for this year."
    i = years.index(y)
    prev = accounts.get(years[i - 1]) if i else None
    rev, profit = a["revenue"], a["profit"]
    s = f"Sales were {money(rev)}"
    if prev:
        ratio = rev / prev["revenue"]
        if ratio >= 3:
            s += f", about {word(round(ratio))} times the year before"
        elif ratio >= 2:
            s += ", more than double the year before"
        else:
            s += f", {'up' if ratio >= 1 else 'down'} {abs(ratio - 1) * 100:.0f}% on the year before"
    result = f"a {'profit' if profit >= 0 else 'loss'} of {money(profit)}"
    earlier = [accounts[p]["profit"] for p in years[:i] if p in accounts]
    if profit > 0 and earlier and max(earlier) <= 0:
        result = f"its first profit, {money(profit)}"
    return f"{s}, with {result}."


def event_sentence(f, last_holders):
    form = f["form"]
    if form == "Incorporation":
        return (f"The company is set up in {f['date']:%B %Y} with {money(f['capital_inr'] / 1e5)} of capital. "
                f"{escape(' and '.join(f['directors']))} are its directors.")
    if form == "Share allotment":
        return f"It raises {money(f['raised_inr'] / 1e5)} by issuing {f['shares']:,} new shares."
    if form == "Loan registered":
        return f"It takes a {money(f['amount_inr'] / 1e5)} loan from {escape(f['lender'])}."
    if form == "Loan repaid":
        return f"The {money(f['amount_inr'] / 1e5)} loan from {escape(f['lender'])} is repaid."
    if form == "Director left":
        return f"{escape(f['name'])} leaves as a director."
    if form == "Director joined":
        return f"{escape(f['name'])} joins as a director."
    if form == "Annual return" and f["shareholders"] != last_holders:
        was = f", up from {word(last_holders)} when last reported" if last_holders and f["shareholders"] > last_holders else ""
        return f"It reports {word(f['shareholders'])} shareholders{was}."
    return ""


def timeline(rows, accounts, years, notes):
    events, holders = {y: [] for y in years}, None
    sources = {y: [] for y in years}
    for f in sorted(rows, key=lambda r: r["date"]):
        if f["form"] == "Accounts" or f["date_unclear"]:
            continue
        text = event_sentence(f, holders)
        holders = f.get("shareholders", holders)
        y = f["financial_year"] or fy_of(f["date"])
        if text:
            events[y].append(line(ICONS[f["form"]], text))
            sources[y].append(f["id"])
    out = []
    for y in years:
        a = accounts.get(y)
        cls = "gap" if not a else "loss" if a["profit"] < 0 else ""
        mood = "missing" if not a else "down" if a["profit"] < 0 else "up"
        body = "".join(events[y]) + line(mood, result_sentence(y, years, accounts))
        links = note_links(notes, y, "years")
        ids = sources[y] + ([a["id"]] if a else [])
        links = f'<p class="notes">Source: {link_ids(", ".join(ids))}' + (f'<span>See note {links}</span>' if links else "") + "</p>"
        out.append(f'<li class="{cls}"><h3>{y}</h3><div>{body}{links}</div></li>')
    undated = "".join(line(ICONS[f["form"]], event_sentence(f, None) + " It is dated before the loan was taken, so we cannot place it in a year.")
                      for f in rows if f["date_unclear"])
    if undated:
        links = "".join(f'<a class="note" href="#{n["key"]}" aria-label="Note {i}: {escape(n["title"])}">{i}</a>'
                        for i, n in enumerate(notes, 1) if n["action"] == "date_unclear")
        out.append(f'<li class="undated"><h3>Date unclear</h3><div>{undated}<p class="notes">Source: {link_ids(", ".join(f["id"] for f in rows if f["date_unclear"]))}<span>See note {links}</span></p></div></li>')
    return "\n".join(out)


def views(rows, accounts, years, notes):
    """One figure, one fact and one question for each kind of reader."""
    def margin(a):
        return f"{a['profit'] / a['revenue'] * 100:.1f}%"

    def card(name, title, figure, visual, fact, ask, ids, key):
        note = "".join(
            f'<span>See note <a class="note" href="#{key}" aria-label="Note {i}: {escape(n["title"])}">{i}</a></span>'
            for i, n in enumerate(notes, 1) if n["key"] == key)
        return (f'<li><h3>{icon(name)}{title}</h3><p class="fig">{figure}</p>{visual}<p>{fact}</p>'
                f'<p class="ask"><b>Ask:</b> {ask}</p>'
                f'<p class="notes">Source: {link_ids(", ".join(ids))}{note}</p></li>')

    # The unbroken run of profitable years up to the latest one.
    run = []
    for y in reversed(years):
        if y not in accounts or accounts[y]["profit"] <= 0:
            break
        run.insert(0, y)
    first, last = accounts[run[0]], accounts[run[-1]]
    loan = next(f for f in rows if f["form"] == "Loan registered")
    repaid = next(f for f in rows if f["form"] == "Loan repaid")
    returns = [f for f in rows if f["form"] == "Annual return"]

    owed, earned = loan["amount_inr"] / 1e5, last["profit"]
    top = max(owed, earned)
    against_loan = (
        f'<div class="mini pair" role="img" aria-label="Profit {money(earned)}, loan {money(owed)}">'
        f'<span>Profit</span><i style="width:{earned / top * 100:.1f}%"></i>'
        f'<span>Loan</span><i class="hollow" style="width:{owed / top * 100:.1f}%"></i></div>')

    marks = []
    for y in years:
        a = accounts.get(y)
        kind, sign = ("none", "?") if not a else ("minus", "−") if a["profit"] < 0 else ("plus", "+")
        marks.append((y, kind, sign))
    names = {"plus": "profit", "minus": "loss", "none": "no accounts"}
    record = (
        f'<div class="mini" role="img" aria-label="{"; ".join(f"{y} {names[k]}" for y, k, _ in marks)}"><div class="strip">'
        + "".join(f'<i class="{k}">{s}</i>' for _, k, s in marks)
        + f'</div><div class="ends"><span>{years[0]}</span><span>{years[-1]}</span></div>'
        '<div class="ends"><span>+ profit&ensp;− loss&ensp;? no accounts</span></div></div>')

    pct = {y: accounts[y]["profit"] / accounts[y]["revenue"] * 100 for y in run}
    margins = (
        f'<div class="mini" role="img" aria-label="Margin: {", ".join(f"{y} {v:.1f}%" for y, v in pct.items())}">'
        + '<div class="cols">'
        + "".join(f'<span><b>{v:.1f}</b><i style="height:{v / max(pct.values()) * 44:.0f}px"></i></span>' for v in pct.values())
        + f'</div><div class="ends"><span>{run[0]}</span><span>{run[-1]}</span></div></div>')

    return "\n".join([
        card("bank", "If you lend to it", money(last["profit"]),
             against_loan, f"Profit in {run[-1]}. Its one loan on file was {money(loan['amount_inr'] / 1e5)}.",
             "When was that loan repaid? The date on file cannot be relied on.",
             [last["id"], loan["id"], repaid["id"]], "loan-repaid-date"),
        card("truck", "If you supply it", f"{word(len(run)).capitalize()} years",
             record, f"In profit every year from {run[0]} to {run[-1]}. The file does not show whether it pays bills on time.",
             "Can we see the 2020-21 accounts, and speak to another supplier?",
             [accounts[y]["id"] for y in run], "missing-2020-21"),
        card("shares", "If you invest in it", f"{margin(first)} to {margin(last)}",
             margins, f"Profit margin, {run[0]} to {run[-1]}. It is keeping more of each sale as it grows.",
             f"Who are the {word(returns[-1]['shareholders'])} shareholders, and when did they join?",
             [first["id"], last["id"], returns[-1]["id"]], "missing-returns"),
    ])


def findings(notes):
    return "\n".join(
        f'<details id="{n["key"]}"{" open" if i == 1 else ""}><summary><span class="n">{i}</span>'
        f'<span class="t">{escape(n["title"])}</span><span class="tag {n["confidence"]}">{LABELS[n["confidence"]]}</span></summary>'
        f'<dl><dt>What was filed</dt><dd>{link_ids(n["filed"])}</dd><dt>What we did</dt><dd>{escape(n["did"])}</dd>'
        f'<dt>Why</dt><dd>{escape(n["why"])}</dd></dl></details>'
        for i, n in enumerate(notes, 1))


def table(accounts, years):
    out = []
    for y in years:
        a = accounts.get(y)
        if a:
            star = "*" if a["assumed"] else ""
            out.append(f'<tr><th scope="row">{y}</th><td>{num(a["revenue"], 1)}{star}</td>'
                       f'<td>{num(a["profit"], 1)}{star}</td><td>{num(a["profit"] / a["revenue"] * 100, 1)}%</td><td>{link_ids(a["id"])}</td></tr>')
        else:
            out.append(f'<tr><th scope="row">{y}</th><td colspan="4">No accounts in file</td></tr>')
    return "\n".join(out)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles may not default to it
    company, raw, rows, accounts, years, notes = load()
    first, last = accounts[years[0]], accounts[years[-1]]
    margin = last["profit"] / last["revenue"] * 100
    page = Template((HERE / "template.html").read_text(encoding="utf-8")).substitute(
        company=escape(company),
        first_rev=f"₹{first['revenue']:.0f}&nbsp;lakh",
        last_rev_round=f"₹{last['revenue'] / 100:.0f}&nbsp;crore",
        n_years=word(len(years)),
        last_year=years[-1],
        revenue=money(last["revenue"]), profit=money(last["profit"]),
        margin=f"{margin:.1f}%", kept=f"₹{margin:.0f}",
        n_notes=word(len(notes)).capitalize(),
        switch=switch(accounts, years), n_filings=len(raw), originals=original_filings(raw, notes),
        revenue_chart=both_charts("revenue", years, accounts, notes, 100, 2),
        profit_chart=both_charts("profit", years, accounts, notes, 1, 1),
        timeline=timeline(rows, accounts, years, notes),
        views=views(rows, accounts, years, notes),
        findings=findings(notes), table=table(accounts, years))
    (HERE / "index.html").write_text(page, encoding="utf-8")
    for y in years:
        a = accounts.get(y)
        print(y, *( (num(a["revenue"], 1), num(a["profit"], 1), a["id"]) if a else ("gap",)))


main()

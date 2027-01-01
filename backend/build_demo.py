"""Build a new, static-only directory. No API server or credentials required."""
import asyncio
from html import escape
from pathlib import Path

from offercheck.ingestion import extract
from offercheck.providers import Demo
from offercheck.scenarios import SAMPLES
from offercheck.workflow import Investigation

ROOT = Path(__file__).resolve().parents[1]


async def pages():
    links = []
    output = {}
    for n, (name, message) in enumerate(SAMPLES.items(), 1):
        fields = extract(message)["fields"]
        result = await Investigation(Demo(), lambda _: None).run(
            fields.get("company", ""), fields.get("title", ""), fields.get("domain", ""), message, fields.get("reference", ""))
        filename = f"case-{n}.html"
        links.append(f'<a href="{filename}">{escape(name)}</a>')
        # Completion order varies across worker threads. Keep static evidence IDs stable.
        order = ("sender", "message", "employer", "registry", "vacancy_search", "vacancy", "context")
        evidence = sorted(result["evidence"], key=lambda item: order.index(item["check"]) if item["check"] in order else len(order))
        def quote(item):
            span=item.get("context_span") or item.get("span")
            if not span:
                return ""
            return "<blockquote>“"+escape(message[slice(*span)])+"”</blockquote>"

        rows = "".join(
            f'<details class="panel"><summary>E{index} · {escape(i["check"])} · {escape(i["state"])} · +{i["points"]}</summary>'
            f'<p>{escape(i["detail"])} · {escape(i["source"])} {escape(i.get("why", ""))}</p>{quote(i)}</details>'
            for index, i in enumerate(evidence, 1))
        verdict = ("Inconclusive — insufficient evidence" if result["risk"] == "Inconclusive"
                   else f'{result["risk"]} · {result["heuristic_points"]}/100')
        verdict = escape(result.get("headline",verdict))
        interaction = result["interaction"]
        combined = ""
        if interaction:
            refs = {item["id"]: f"E{index}" for index, item in enumerate(evidence, 1)}
            pair = " + ".join(refs[key] for key in interaction["evidence"])
            combined = (f'<p>{pair} · {escape(interaction["reason"])}. '
                        f'Minimum {interaction["floor"]} heuristic points (+{interaction["added"]}). '
                        'Only the strongest combination applies.</p>')
        findings = "".join(
            f'<li class="{escape(k["state"])}">{escape(k.get("text") or k["check"].replace("_"," ")+" unresolved")}</li>'
            for k in result["key_findings"])
        dimensions = "".join(
            f'<div><small>{escape(d["label"])}</small><strong class="{escape(d["state"])}">'
            f'{escape(d["description"])}</strong></div>' for d in result["dimensions"])
        output[filename] = (
            f'<p><a href="index.html">All scenarios</a></p><h2>{escape(name)}</h2>'
            f'<div class="paper">{escape(message)}</div>'
            '<h3>What would you verify before responding?</h3>'
            '<details class="panel reveal"><summary>Reveal the assessment and recommended action</summary>'
            f'<section><h2>{verdict}</h2>{combined}'
            f'<p>{result["opportunity"]} · Fixed rules · {len(result["objectives"])-len(result["unresolved"])}/{len(result["objectives"])} objectives supported</p>'
            f'<p>{escape(result["summary"])}</p>'
            f'<div class="nextAction{" urgent" if result["heuristic_points"]>=40 else ""}">{escape(result["immediate"])}</div>'
            f'<ul class="highlights">{findings}</ul><div class="dimensions">{dimensions}</div>'
            f'<p>{result["warning"]} Missing evidence adds no points.</p>'
            f'<p>Unresolved checks · {", ".join(result["unresolved"]) or "None among core checks"}</p>'
            f'<p>{result["advice"]}</p></section></details>'
            f'<details class="panel reveal"><summary>Inspect {len(evidence)} findings and scoring rules</summary>{rows}</details>'
            f'<div class="choices"><a class="solid" href="case-{n%len(SAMPLES)+1}.html">Next case →</a>'
            '<a href="index.html#cases">Choose another case</a></div>')
    source = (ROOT / "frontend/src/index.html").read_text(encoding="utf-8")
    landing = source.split("<!-- landing -->")[1].split("<!-- end landing -->")[0]
    landing = landing.replace('id="investigate" href="#workspace">Investigate an offer',
                              'href="#cases">Explore cases').replace('id="tryDemo" href="#workspace"', 'href="case-1.html"')
    landing = landing.replace("Do examples use live research?", "Does this showcase use live research?").replace(
        "Examples are fictional. With your approval they use real provider searches and may consume free credits.",
        "No. Every report here is precomputed from fictional messages and synthetic evidence.")
    landing = landing.replace("Try an example", "Inspect the first case").replace(
        "Check who sent your job offer, whether the role exists and what the message asks you to do before you reply.",
        "Read a fictional message, decide what you would check, then reveal the assessment and inspect the evidence. No live searches or uploads.")
    output["index.html"] = (landing + '<section class="feature" id="cases"><h2>Fictional case files</h2>'
                            '<div class="caseLinks">' + "".join(links) + "</div></section>")
    for filename, body in output.items():
        yield filename, ('''<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OfferCheck · Public demo</title><link rel="stylesheet" href="dashboard.css">
<header><div class="wrap bar"><a class="brand" href="index.html">OfferCheck</a>
<span class="tag">Synthetic demonstration</span></div></header>'''
                         + ('<main class="wrap">' if filename == 'index.html' else
                            '<main class="wrap showcase"><div class="intro"><h1>Investigate this message</h1>'
                            '<p>Fictional case · Synthetic evidence · No live checks or uploads</p></div>')
                         + body + "</main></html>")


async def build(showcase=False, release=False):
    dest = ROOT / "dist"
    if dest.is_symlink():
        raise ValueError("Expected a repository directory")
    if release:
        dest = dest / "release"
    elif showcase:
        dest = dest / "showcase"
    dest.mkdir(parents=True,exist_ok=False)
    (dest / "dashboard.css").write_bytes((ROOT / "frontend/src/dashboard.css").read_bytes())
    async for filename, html in pages():
        (dest / filename).write_text(html, encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    output=parser.add_mutually_exclusive_group()
    output.add_argument("--showcase", action="store_true")
    output.add_argument("--release", action="store_true")
    asyncio.run(build(**vars(parser.parse_args())))

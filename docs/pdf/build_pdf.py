#!/usr/bin/env python3
"""Build docs/ETL_ELT_Data_Pipeline_Testing_Guide.pdf from the Markdown tutorials.

Needs: pip install markdown playwright pymupdf  &&  python -m playwright install chromium
Run:   python docs/pdf/build_pdf.py

How it works: Markdown -> one branded HTML file -> PDF with headless Chromium. It renders twice:
the first pass finds the page each chapter starts on, the second fills in the table of contents.
"""
import datetime
import html
import os
import re
import sys

import markdown
import pymupdf
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(HERE)
ROOT = os.path.dirname(DOCS)
TUT = os.path.join(DOCS, "tutorials")
OUT_PDF = os.path.join(DOCS, "ETL_ELT_Data_Pipeline_Testing_Guide.pdf")
OUT_HTML = os.path.join(HERE, "guide.html")

NAVY, BLUE, LIGHT = "#1F2749", "#008ADD", "#7CC8F5"

PARTS = [
    ("Part 1", "Fundamentals", "ETL and ELT, lakes and warehouses, medallion layers, and running the pipeline on your laptop.", ["00", "01"]),
    ("Part 2", "Test design and SQL", "What to test at each hop, where expected results come from, the SQL reconciliation patterns and the core quality tests.",
     ["02", "03", "04"]),
    ("Part 3", "Advanced pipeline testing", "Incremental loads and CDC, SCD Type 2, idempotent re-runs, schema drift, report reconciliation, performance, and the defect hunt.",
     ["05", "06", "07", "08", "09", "10"]),
    ("Part 4", "Tools, cloud and CI", "dbt and other data quality tools, the mapping to AWS, PHI-aware test data, and CI with GitHub Actions.",
     ["11", "12", "13", "14"]),
    ("Part 5", "Interview Q&A and SQL cheat sheet", "Twenty questions with answers, and the queries to know by heart.", ["15"]),
]


def tutorial_files():
    files = {}
    for f in sorted(os.listdir(TUT)):
        m = re.match(r"(\d\d)-.*\.md$", f)
        if m:
            files[m.group(1)] = os.path.join(TUT, f)
    return files


def md_to_html(text, num):
    # Drop navigation lines; they make no sense on paper.
    text = re.sub(r"^\*\*(Next|Previous):\*\*.*$", "", text, flags=re.M)
    # <details> answer blocks -> styled boxes rendered as Markdown.
    text = re.sub(r"<details><summary>(.*?)</summary>",
                  lambda m: '<div class="answers" markdown="1">\n\n**%s**\n' % m.group(1), text)
    text = text.replace("</details>", "</div>")
    # Links to other tutorials or repo files become plain text with the path in code style.
    text = re.sub(r"(?<!!)\[([^\]]+)\]\((?!https?://)([^)]+)\)", lambda m: m.group(1), text)
    # Images in docs/images are referenced relative to the tutorials folder.
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "md_in_html", "sane_lists"])
    body = body.replace('src="../images/', 'src="../images/')
    # First H1 becomes the chapter title block.
    body = re.sub(r"<h1>(.*?)</h1>", lambda m: '<h1 class="chapter-title" id="ch-%s">%s</h1>' % (num, m.group(1)), body, count=1)
    # Blockquote right after the title = chapter goal box.
    body = body.replace("<blockquote>", '<div class="goal">', 1).replace("</blockquote>", "</div>", 1)
    return body


def chapter_title(path):
    with open(path, encoding="utf-8") as f:
        first = f.readline()
    return first.lstrip("# ").strip()


def build_html(page_numbers=None):
    files = tutorial_files()
    logo = os.path.join(DOCS, "images", "k11_logo.png").replace("\\", "/")
    today = datetime.date.today().strftime("%B %Y")

    toc_rows = []
    for part, title, _, nums in PARTS:
        pn = (page_numbers or {}).get("part-" + part, "")
        toc_rows.append('<tr class="toc-part"><td><a href="#part-%s">%s · %s</a></td><td>%s</td></tr>'
                        % (part.replace(" ", ""), part, html.escape(title), pn))
        for n in nums:
            t = chapter_title(files[n])
            pn = (page_numbers or {}).get(n, "")
            toc_rows.append('<tr><td class="toc-ch"><a href="#ch-%s">%s</a></td><td>%s</td></tr>' % (n, html.escape(t), pn))

    chapters = []
    for part, title, blurb, nums in PARTS:
        chapters.append(
            '<section class="part-page" id="part-%s"><div class="part-label">%s</div><div class="part-title">%s</div>'
            '<div class="part-blurb">%s</div><div class="part-list">%s</div></section>'
            % (part.replace(" ", ""), part, html.escape(title), html.escape(blurb),
               "".join("<div>%s</div>" % html.escape(chapter_title(files[n])) for n in nums)))
        for n in nums:
            with open(files[n], encoding="utf-8") as f:
                chapters.append('<section class="chapter">%s</section>' % md_to_html(f.read(), n))

    with open(os.path.join(HERE, "guide.css"), encoding="utf-8") as f:
        css = f.read()

    return """<!doctype html><html><head><meta charset="utf-8"><title>ETL / ELT Data Pipeline Testing Guide</title>
<style>{css}</style></head><body>
<section class="cover">
  <div class="cover-top"><img src="file:///{logo}" class="cover-logo"><div class="cover-brand">K11 TECH LAB</div></div>
  <div class="cover-main">
    <div class="cover-kicker">Beginner to advanced</div>
    <div class="cover-title">ETL / ELT Data<br>Pipeline Testing</div>
    <div class="cover-sub">Fundamentals · Test design and SQL reconciliation · Incremental loads, SCD2, idempotency and schema drift · dbt, data quality tools and AWS · Interview Q&amp;A and SQL cheat sheet</div>
    <div class="cover-bar"></div>
  </div>
  <div class="cover-bottom">
    <div>Hands-on companion to the GitHub repository<br><b>K11-Software-Solutions/etl-elt-data-pipeline-testing</b></div>
    <div class="cover-meta">Kavita Jadhav · K11 Software Solutions · {today}<br>Python 3.11 · DuckDB 1.5.6 · pytest · dbt</div>
  </div>
</section>

<section class="front">
  <h1 class="front-title">How to use this guide</h1>
  <p>This guide takes you from "what is ETL?" to finding ten planted bugs in a data pipeline with tests you wrote. Every chapter has matching code in the repository: a complete, local <b>claims pipeline</b> with an ETL path and an ELT path, 59 pytest tests, SQL checks and a dbt project. It runs on a laptop with Python only: no cloud account, no bill.</p>
  <div class="callout"><b>The scenario used throughout.</b> Every night, healthcare claims files from client organisations land in a data lake (S3 on AWS). A job cleans and transforms them into a warehouse (Glue and Redshift), a notification reports the counts (Lambda), and users read dashboards (QuickSight). Here each piece has a local stand-in, with the same table names: <b>stg_claims, fact_claims, dim_member</b> (SCD Type 2), <b>dim_provider</b> and <b>claims_rejects</b>.</div>
  <h2>Set up once</h2>
<pre><code>git clone https://github.com/K11-Software-Solutions/etl-elt-data-pipeline-testing
cd etl-elt-data-pipeline-testing
pip install -r requirements.txt       # duckdb + pytest
python -m pipeline all                # build the lake and the warehouse
python -m pytest                      # clean mode: every test passes
python -m pytest --mode defects       # ten planted defects: tests fail on purpose</code></pre>
  <h2>Suggested pace</h2>
  <table><tr><th>Week</th><th>Chapters</th><th>Outcome</th></tr>
  <tr><td>1</td><td>00–04</td><td>You can explain the pipeline, write the reconciliation SQL from memory and read every core test.</td></tr>
  <tr><td>2</td><td>05–10</td><td>You can test incremental loads, SCD2, re-runs, schema drift and reports, and find the planted defects.</td></tr>
  <tr><td>3</td><td>11–15</td><td>You can run dbt tests, map the pipeline to AWS, set up CI and answer interview questions with examples.</td></tr></table>
  <h2>A note on numbers and on what was run</h2>
  <p>All results in this guide are <b>lab results</b> from synthetic data on a laptop (Windows 11, Python 3.11, DuckDB 1.5.6, dbt-core 1.10). They are real outputs of this repository, useful for learning, and <b>not</b> measurements of any real system or AWS service. There is no real patient data anywhere in the repository.</p>
  <p>Run and checked: both pipeline paths, the full test suite in clean mode and in defects mode, each defect on its own, the dbt project, and the performance test. <b>Not run:</b> the optional AWS lab outline in chapter 12, and the Great Expectations, Glue Data Quality and Deequ snippets in chapter 11, which are described at a "know what it does" level. Companion guides cover performance testing with JMeter and k6.</p>
</section>

<section class="toc"><h1 class="front-title">Contents</h1><table class="toc-table">{toc}</table></section>
{chapters}
<section class="back-cover"><img src="file:///{logo}" class="back-logo"><div class="back-text">K11 Software Solutions · K11 Tech Lab<br>github.com/K11-Software-Solutions</div></section>
</body></html>""".format(css=css, logo=logo, today=today, toc="\n".join(toc_rows), chapters="\n".join(chapters))


HEADER = '<div></div>'
FOOTER = ('<div style="width:100%;font-family:Segoe UI,Arial,sans-serif;font-size:8px;color:#6b7280;padding:0 18mm;'
          'display:flex;justify-content:space-between"><span>K11 Tech Lab · ETL / ELT Data Pipeline Testing</span>'
          '<span><span class="pageNumber"></span></span></div>')


def render(page_numbers=None):
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(build_html(page_numbers))
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 794, "height": 1123})  # A4 at 96 dpi
        pg.goto("file:///" + OUT_HTML.replace("\\", "/"))
        pg.wait_for_load_state("networkidle")
        pg.emulate_media(media="print")
        too_wide = pg.evaluate("""() => [...document.querySelectorAll('table, pre, img')]
            .filter(e => e.getBoundingClientRect().right > 794).map(e => e.innerText.slice(0, 60))""")
        if too_wide:
            # Chromium would shrink EVERY page to fit the widest element, so stop here.
            raise SystemExit("Elements wider than A4: %s" % too_wide)
        pg.pdf(path=OUT_PDF, format="A4", print_background=True, display_header_footer=True,
               header_template=HEADER, footer_template=FOOTER, prefer_css_page_size=True)
        b.close()


def find_pages():
    """Chromium stores each id= anchor as a named destination; map them to 1-based page numbers."""
    doc = pymupdf.open(OUT_PDF)
    found = {}
    for name, dest in doc.resolve_names().items():
        if name.startswith("ch-"):
            found[name[3:]] = dest["page"] + 1
        elif name.startswith("part-Part"):
            found["part-Part " + name[len("part-Part"):]] = dest["page"] + 1
    doc.close()
    return found


def _part_of(n):
    for part, _, _, nums in PARTS:
        if n in nums:
            return part
    return ""


def mask_footer_on_full_bleed_pages(pages):
    """Chromium prints the footer on every page; hide it on the navy cover, part and back pages."""
    doc = pymupdf.open(OUT_PDF)
    navy = tuple(int(NAVY[i:i + 2], 16) / 255 for i in (1, 3, 5))
    full_bleed = {1, len(doc)} | {v for k, v in pages.items() if k.startswith("part-")}
    for n in full_bleed:
        page = doc[n - 1]
        r = page.rect
        page.add_redact_annot(pymupdf.Rect(0, r.height - 50, r.width, r.height), fill=navy)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    doc.save(OUT_PDF + ".tmp", garbage=3, deflate=True)
    doc.close()
    os.replace(OUT_PDF + ".tmp", OUT_PDF)


if __name__ == "__main__":
    render()
    pages = find_pages()
    render(pages)
    mask_footer_on_full_bleed_pages(pages)
    doc = pymupdf.open(OUT_PDF)
    print("Wrote %s (%d pages). TOC entries found: %d" % (OUT_PDF, len(doc), len(pages)))
    missing = [n for n in tutorial_files() if n not in pages]
    if missing:
        print("WARNING: no page found for chapters", missing, file=sys.stderr)

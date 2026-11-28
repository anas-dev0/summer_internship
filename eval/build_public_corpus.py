"""
Build the public evaluation corpus: Wikipedia articles (English and French)
on overlapping Tunisia-related topics, converted to Word documents that keep
headings, paragraphs, lists and tables (infobox + data tables).

Overlapping topics are deliberate: the same places, people and dates appear
in several documents, so retrieval has to beat realistic distractors.

    docker compose exec api python -m eval.build_public_corpus

Writes eval/corpus/*.docx and eval/corpus/SOURCES.md (titles, revision ids,
licence). Wikipedia text is licensed CC BY-SA 4.0; the documents are
converted and truncated versions of the cited revisions.
"""
from __future__ import annotations

import argparse
import re
import time

import requests
from bs4 import BeautifulSoup, Tag
from docx import Document as DocxDocument

from eval.common import CORPUS_DIR

ARTICLES = [
    ("en", "Tunisia"),
    ("en", "Economy of Tunisia"),
    ("en", "Tunis"),
    ("en", "Sfax"),
    ("en", "Sousse"),
    ("en", "Carthage"),
    ("en", "Kairouan"),
    ("en", "Djerba"),
    ("en", "Tunisian revolution"),
    ("en", "Habib Bourguiba"),
    ("en", "Tunisian cuisine"),
    ("fr", "Économie de la Tunisie"),
    ("fr", "Révolution tunisienne"),
    ("fr", "Bizerte"),
    ("fr", "Monastir (Tunisie)"),
    ("fr", "Gafsa"),
]

MAX_WORDS = 2500
USER_AGENT = "kortex-eval-corpus-builder/1.0 (RAG retrieval benchmark)"

SKIP_SECTIONS = {
    "references", "notes", "see also", "external links", "further reading",
    "bibliography", "sources", "citations", "footnotes",
    "références", "notes et références", "liens externes", "voir aussi",
    "bibliographie", "articles connexes", "annexes",
}
DROP_SELECTORS = [
    "sup.reference", "sup.noprint", "span.mw-editsection", "style", "script",
    "figure", "img", ".navbox", ".reflist", ".references", ".hatnote",
    ".metadata", ".ambox", ".mw-empty-elt", ".noprint", ".thumb", ".gallery",
    ".sistersitebox", ".bandeau-container", ".bandeau-portail", ".homonymie",
    "link", "meta",
]


def clean_text(text: str) -> str:
    text = re.sub(r"\[\s*\d+\s*\]", "", text)
    text = re.sub(r"\[(?:note|n)\s*\d+\]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def table_rows(table: Tag, max_rows: int = 40, max_cols: int = 8) -> list[list[str]]:
    rows = []
    for tr in table.find_all("tr"):
        cells = [clean_text(c.get_text(" ")) for c in tr.find_all(["th", "td"], recursive=False)]
        cells = [c for c in cells][:max_cols]
        if any(cells):
            rows.append(cells)
        if len(rows) >= max_rows:
            break
    return rows


def infobox_rows(table: Tag) -> list[list[str]]:
    rows = []
    for tr in table.find_all("tr"):
        th, td = tr.find("th"), tr.find("td")
        if th is None or td is None:
            continue
        label, value = clean_text(th.get_text(" ")), clean_text(td.get_text(" "))
        if label and value and len(value) < 300:
            rows.append([label, value])
    return rows


def fetch(lang: str, title: str) -> tuple[str, str]:
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/html/{requests.utils.quote(title.replace(' ', '_'))}"
    for attempt in range(6):
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
        if resp.status_code != 429:
            break
        wait = int(resp.headers.get("retry-after", 0) or 0) or 10 * (attempt + 1)
        print(f"  rate limited, waiting {wait}s ...", flush=True)
        time.sleep(wait)
    resp.raise_for_status()
    etag = resp.headers.get("etag", "")
    revision = etag.split("/")[0].replace('W/"', "").strip('"') if etag else "unknown"
    return resp.text, revision


def build_docx(lang: str, title: str, html: str) -> tuple[DocxDocument, int]:
    soup = BeautifulSoup(html, "html.parser")
    body = soup.body or soup

    infobox = body.select_one("table.infobox, table.infobox_v2, table.infobox_v3, div.infobox_v3")
    infobox_data = infobox_rows(infobox) if infobox is not None else []
    if infobox is not None:
        infobox.decompose()
    for selector in DROP_SELECTORS:
        for node in body.select(selector):
            node.decompose()

    doc = DocxDocument()
    doc.add_heading(title, level=0)
    words = 0

    if infobox_data:
        doc.add_heading("Key facts" if lang == "en" else "Fiche synthétique", level=1)
        add_table(doc, infobox_data[:30], header=False)

    stop = False
    skipping = False
    for node in body.find_all(["h2", "h3", "h4", "p", "ul", "ol", "table"]):
        if stop:
            break
        # Only top-level blocks: skip elements nested in lists/tables we already render.
        if node.find_parent(["table", "li"]) is not None:
            continue
        name = node.name
        text = clean_text(node.get_text(" "))

        if name in ("h2", "h3", "h4"):
            if name == "h2":
                skipping = text.lower() in SKIP_SECTIONS
                if words >= MAX_WORDS:
                    stop = True
                    continue
            if not skipping and text:
                doc.add_heading(text, level={"h2": 1, "h3": 2, "h4": 3}[name])
            continue
        if skipping or not text:
            continue

        if name == "p":
            if len(text.split()) < 4:
                continue
            doc.add_paragraph(text)
            words += len(text.split())
        elif name in ("ul", "ol"):
            for li in node.find_all("li", recursive=False):
                item = clean_text(li.get_text(" "))
                if item:
                    doc.add_paragraph(item, style="List Bullet" if name == "ul" else "List Number")
                    words += len(item.split())
        elif name == "table" and "wikitable" in (node.get("class") or []):
            rows = table_rows(node)
            if len(rows) >= 2:
                caption = node.find("caption")
                if caption is not None and clean_text(caption.get_text(" ")):
                    doc.add_paragraph(clean_text(caption.get_text(" ")))
                add_table(doc, rows, header=True)
                words += sum(len(" ".join(r).split()) for r in rows)
    return doc, words


def add_table(doc: DocxDocument, rows: list[list[str]], header: bool) -> None:
    n_cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=n_cols)
    table.style = "Table Grid"
    for i, row in enumerate(rows):
        for j in range(n_cols):
            table.cell(i, j).text = row[j] if j < len(row) else ""
            if header and i == 0:
                for run in table.cell(i, j).paragraphs[0].runs:
                    run.bold = True


def slug(lang: str, title: str) -> str:
    s = title.lower()
    s = re.sub(r"[éèêë]", "e", s)
    s = re.sub(r"[àâ]", "a", s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return f"{lang}_{s}.docx"


def main(max_words: int) -> None:
    global MAX_WORDS
    MAX_WORDS = max_words
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    sources = []
    for lang, title in ARTICLES:
        name = slug(lang, title)
        html, revision = fetch(lang, title)
        doc, words = build_docx(lang, title, html)
        doc.save(CORPUS_DIR / name)
        url = f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}"
        sources.append((name, title, lang, url, revision, words))
        print(f"{words:6} words  {name}")
        time.sleep(3)  # be polite to the API

    lines = [
        "# Evaluation corpus sources",
        "",
        "Converted from Wikipedia articles (text: [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)).",
        "Each document keeps headings, lists, the infobox and data tables, without references,",
        f"and is truncated at the first section boundary after ~{MAX_WORDS} words.",
        "",
        "| File | Article | Language | Revision | Words |",
        "|---|---|---|---|---|",
    ]
    for name, title, lang, url, revision, words in sources:
        lines.append(f"| `{name}` | [{title}]({url}) | {lang} | {revision} | {words} |")
    (CORPUS_DIR / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {len(sources)} documents to {CORPUS_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the public evaluation corpus")
    parser.add_argument("--max-words", type=int, default=MAX_WORDS)
    args = parser.parse_args()
    main(args.max_words)

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def authors_join(authors: list[str]) -> str:
    return ", ".join(authors) if authors else "Unknown Author"


def format_gb2015(meta: dict[str, Any]) -> str:
    import re
    marks = {"journal-article": "J", "article-journal": "J", "book": "M", "monograph": "M",
             "proceedings-article": "C", "paper-conference": "C", "conference-paper": "C",
             "patent": "P", "webpage": "EB/OL", "web-page": "EB/OL", "electronic": "EB/OL",
             "standard": "S", "thesis": "D", "dissertation": "D", "report": "R"}
    code = meta.get("typeCode") or marks.get(meta.get("type", ""))
    repairs = []
    if not code:
        code = "?"
        repairs.append("文献类型")
    authors = meta.get("authors") or []
    names = []
    for name in authors[:3]:
        if isinstance(name, dict):
            name = ", ".join(filter(None, [name.get("family"), name.get("given")]))
        if re.search(r"[\u4e00-\u9fff]", name):
            names.append(name)
        elif "," in name:
            family, given = name.split(",", 1)
            names.append(f"{family.strip().upper()} {''.join(x[0].upper() for x in given.split() if x)}".strip())
        else:
            parts = name.split()
            names.append((parts[-1].upper() + " " + " ".join(x[0].upper() for x in parts[:-1])).strip() if parts else "")
    if not names and code != "S":
        repairs.append("作者")
    author = ", ".join(names)
    if len(authors) > 3:
        author += ", 等" if any(re.search(r"[\u4e00-\u9fff]", x) for x in names) else ", et al"
    title = meta.get("title") or "待补题名"
    year = str(meta.get("year") or str(meta.get("publicationDate", ""))[:4])
    if not year and code != "EB/OL":
        repairs.append("年份")
    venue = meta.get("journal") or meta.get("venue") or ""
    publisher = meta.get("publisher") or meta.get("institution") or ""
    place = meta.get("place") or meta.get("publisherPlace") or ""
    suffix = ""
    pages = str(meta.get("pages") or "")
    online = bool(meta.get("url") or str(code).endswith("/OL"))
    bare_code = str(code).split("/")[0]
    if bare_code == "J":
        if not venue:
            repairs.append("刊名")
        details = year + (f", {meta['volume']}" if meta.get("volume") else "")
        if meta.get("issue"):
            details += f"({meta['issue']})"
        if pages:
            details += f": {pages}"
        else:
            repairs.append("页码或文章编号")
        suffix = f"{venue}, {details}"
    elif bare_code == "C":
        container = meta.get("containerTitle") or venue
        if not container:
            repairs.append("论文集名")
        if not publisher:
            repairs.append("出版者")
        suffix = f"//{meta.get('editors', '') + '. ' if isinstance(meta.get('editors'), str) and meta.get('editors') else ''}{container}. {place}: {publisher}, {year}" + (f": {pages}" if pages else "")
    elif bare_code in {"M", "D", "R", "S"}:
        if bare_code != "S" and not publisher:
            repairs.append("出版者或存放单位")
        if bare_code != "S" and not place:
            repairs.append("出版地或存放地")
        publication = (f"{place}: " if place else "") + publisher
        suffix = publication + (", " if publication and year else "") + year + (f": {pages}" if pages else "")
        if bare_code == "S" and meta.get("standardNumber"):
            title = f"{meta['standardNumber']}. {title}"
        if bare_code == "M" and meta.get("edition"):
            suffix = f"{meta['edition']}. " + suffix
    elif bare_code == "P":
        number = meta.get("patentNumber") or ""
        if not number:
            repairs.append("专利号")
        title += (": " + str(meta.get("country") or "") + ", " + number).rstrip(", ")
        suffix = str(meta.get("publicationDate") or year)
    else:
        suffix = year
    if online:
        access = meta.get("accessDate") or ""
        url = meta.get("url") or ""
        if not access:
            repairs.append("引用日期")
        if not url:
            repairs.append("访问路径")
        if not str(code).endswith("/OL"):
            code += "/OL"
        suffix += f"[{access}]. {url}"
    text = (author + ". " if author else "") + f"{title}[{code}]. " + suffix.strip() + "."
    if repairs:
        text += " [需要修复: " + ", ".join(repairs) + "]"
    return text


def format_citation(meta: dict[str, Any], style: str) -> str:
    title = meta.get("title") or "Untitled"
    authors = meta.get("authors") or []
    year = str(meta.get("year") or meta.get("publicationDate", "")[:4] or "N/A")
    journal = meta.get("venue") or meta.get("journal") or "Unknown Journal"
    volume = meta.get("volume") or ""
    issue = meta.get("issue") or ""
    pages = meta.get("pages") or ""
    doi = meta.get("doi") or ""
    url = meta.get("url") or ""
    first_author = authors[0] if authors else "Unknown"
    et_al = " et al." if len(authors) > 1 else ""

    if style in {"GB/T 7714", "GB/T 7714-2015"}:
        return format_gb2015(meta)

    if style == "APA":
        details = ""
        if volume:
            details += f", {volume}"
        if issue:
            details += f"({issue})"
        if pages:
            details += f", {pages}"
        doi_str = f" https://doi.org/{doi}" if doi else (f" {url}" if url else "")
        return f"{authors_join(authors)} ({year}). {title}. {journal}{details}.{doi_str}"

    if style == "IEEE":
        details = ""
        if volume:
            details += f", vol. {volume}"
        if issue:
            details += f", no. {issue}"
        if pages:
            details += f", pp. {pages}"
        return f'{first_author}{et_al}, "{title}," {journal}{details}, {year}.'

    if style == "MLA":
        details = year
        if volume:
            details = f"vol. {volume}, " + details
        if issue:
            details = f"no. {issue}, " + details
        if pages:
            details += f", pp. {pages}"
        return f'{first_author}{et_al}. "{title}." {journal}, {details}.'

    return f"{authors_join(authors)}. {title}. {journal}, {year}."


def format_refs(refs: list[dict[str, Any]], style: str) -> list[dict[str, Any]]:
    updated = []
    for ref in refs:
        new_ref = dict(ref)
        meta = new_ref.get("metadata")
        if isinstance(meta, dict) and meta.get("title"):
            new_ref["description"] = format_citation(meta, style)
        elif not new_ref.get("description"):
            new_ref["description"] = "[需要修复: 缺少参考文献信息]"
        elif "需要修复" not in new_ref["description"]:
            new_ref["description"] = f"{new_ref['description']} [需要修复: 缺少结构化元数据]"
        updated.append(new_ref)
    return updated


def fetch_crossref(title: str) -> dict[str, Any] | None:
    query = urlencode({"query.bibliographic": title, "rows": 1})
    req = Request(f"https://api.crossref.org/works?{query}", headers={"User-Agent": "usst-master-thesis/2.0"})
    with urlopen(req, timeout=60) as res:
        data = json.loads(res.read().decode("utf-8"))
    item = (data.get("message", {}).get("items") or [None])[0]
    if not item:
        return None
    return {
        "title": (item.get("title") or [title])[0],
        "authors": [f"{a.get('family', '')}, {a.get('given', '')}".strip(", ") for a in item.get("author", [])],
        "journal": (item.get("container-title") or [""])[0],
        "year": str(((item.get("published") or {}).get("date-parts") or [[""]])[0][0]),
        "volume": item.get("volume") or "",
        "issue": item.get("issue") or "",
        "pages": item.get("page") or "",
        "doi": item.get("DOI") or "",
        "type": item.get("type") or "",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Format references and optionally enrich metadata.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    fmt = sub.add_parser("format")
    fmt.add_argument("refs_json")
    fmt.add_argument("--style", default="GB/T 7714", choices=["GB/T 7714", "GB/T 7714-2015", "APA", "IEEE", "MLA"])
    fmt.add_argument("--out")

    enrich = sub.add_parser("crossref")
    enrich.add_argument("title")

    args = ap.parse_args(argv)
    if args.cmd == "format":
        path = Path(args.refs_json).resolve()
        refs = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(refs, dict):
            refs = refs.get("references") or []
        updated = format_refs(refs, args.style)
        text = json.dumps(updated, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
        else:
            print(text)
    elif args.cmd == "crossref":
        print(json.dumps(fetch_crossref(args.title), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


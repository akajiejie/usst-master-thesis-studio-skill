"""Inspect observable OOXML and content; report pagination checks separately."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import zipfile

from lxml import etree

from usst_profile import RULES, STYLES, ACHIEVEMENTS, tag
from word_xml_core import (NS, build_heading_styles, para_text, extract_style_id,
                           is_front_matter_title, is_back_matter_title, caption_kind)


MANUAL = [
    "与适用届次/学院的正式模板核对2018年规范是否仍适用，并替换官方封面、内封面、授权书及声明。",
    "在Word中更新全部域和整个目录，核对目录页码、三级缩进与不列前置内容。",
    "检查第一章起双面打印无空白页，实际奇偶页眉与当前部分一致，页码居中。",
    "渲染检查字体替换、图及图题同页、图片清晰度/中文轴题、分图、续表标题和资料来源。",
    "逐式核验数学结构、公式居中与编号在右端；附录公式分隔符按学院模板复核。",
    "核对摘要语义与中英文关键词对应，致谢一般不超过一页，学术内容与来源真实。",
]


def check(project_dir, docx_path):
    project = Path(project_dir).resolve()
    docx = Path(docx_path).resolve()
    errors, warnings = [], []

    def problem(bucket, code, message):
        item = {"code": code, "message": message}
        if item not in bucket:
            bucket.append(item)

    with zipfile.ZipFile(docx) as z:
        document = etree.fromstring(z.read("word/document.xml"))
        styles = etree.fromstring(z.read("word/styles.xml"))
        settings = etree.fromstring(z.read("word/settings.xml"))
        rels = etree.fromstring(z.read("word/_rels/document.xml.rels"))
        relations = {n.get("Id"): n.get("Target") for n in rels}
        body = document.find("w:body", NS)
        paragraphs = body.findall("w:p", NS)
        heading_styles = build_heading_styles(styles)
        texts = [para_text(p).strip() for p in paragraphs]
        compact = [re.sub(r"\s+", "", t) for t in texts]
        alltext = "\n".join(document.xpath(".//w:t/text()", namespaces=NS))
        front_end = compact.index("摘要") if "摘要" in compact else 0
        if re.search(r"东南大学|Southeast University", "\n".join(texts[:front_end]), re.I):
            problem(errors, "foreign-school", "封面或前置文件仍含东南大学学校标识。")
        for sect_no, sect in enumerate(body.findall(".//w:sectPr", NS), 1):
            for node_name, expected in (("pgSz", {"w": RULES["page"]["width"], "h": RULES["page"]["height"]}),
                                        ("pgMar", {k: RULES["page"][k] for k in ("top", "bottom", "left", "right", "header", "footer")})):
                node = sect.find("w:" + node_name, NS)
                if node is None or any(abs(int(node.get(tag(k), "0")) - v) > 2 for k, v in expected.items()):
                    problem(errors, "page-geometry", f"第{sect_no}节{node_name}不符合A4及规定页边距/头尾距离。")
            kind = sect.find("w:type", NS)
            if kind is not None and kind.get(tag("val")) in {"oddPage", "evenPage"}:
                problem(warnings, "blank-page-risk", f"第{sect_no}节按奇偶页起节，可能产生空白页。")
        even = settings.find("w:evenAndOddHeaders", NS)
        if even is None or even.get(tag("val"), "1") in {"0", "false", "off"}:
            problem(errors, "even-odd-header", "未启用奇偶页不同页眉。")
        # Check section-specific effective bindings (OOXML may inherit references).
        effective_headers, effective_footers = {}, {}
        after_abstract = False
        for node in body:
            if node.tag == tag("p") and re.sub(r"\s+", "", para_text(node)) == "摘要":
                after_abstract = True
            sect = node if node.tag == tag("sectPr") else node.find("w:pPr/w:sectPr", NS)
            if sect is None:
                continue
            for k, refs in (("header", effective_headers), ("footer", effective_footers)):
                for ref in sect.findall(f"w:{k}Reference", NS):
                    refs[ref.get(tag("type"))] = ref.get("{" + NS["r"] + "}id")
            if not after_abstract:
                continue
            for typ in ("default", "even"):
                rid = effective_headers.get(typ)
                target = relations.get(rid, "")
                name = "word/" + target.lstrip("/") if not target.startswith("/") else target.lstrip("/")
                if not target or name not in z.namelist():
                    problem(errors, "header-binding", f"摘要后某节缺少{typ}页眉。")
                    continue
                xml = etree.fromstring(z.read(name))
                ht = "".join(xml.xpath(".//w:t/text()", namespaces=NS)).strip()
                if re.search(r"东南大学|Southeast University", ht, re.I):
                    problem(errors, "foreign-school-header", "页眉仍含东南大学学校标识。")
                if typ == "even" and ht != "上海理工大学硕士学位论文":
                    problem(errors, "even-header-text", "偶数页页眉不是上海理工大学硕士学位论文。")
                if not ht:
                    problem(errors, "empty-header", "摘要后存在空页眉。")
                for p in xml.findall("w:p", NS):
                    inspect_format(p, STYLES["header"], "页眉", errors)
                rid = effective_footers.get(typ)
                target = relations.get(rid, "")
                name = "word/" + target if not target.startswith("/") else target.lstrip("/")
                if not target or name not in z.namelist():
                    problem(errors, "footer-binding", f"摘要后某节缺少{typ}页脚。")
                else:
                    xml = etree.fromstring(z.read(name))
                    if not any("PAGE" in t for t in xml.xpath(".//w:instrText/text()", namespaces=NS)):
                        problem(errors, "page-field", "摘要后某页脚缺少PAGE页码域。")
                    for p in xml.findall("w:p", NS):
                        inspect_format(p, STYLES["footer"], "页脚", errors)
        required = ["摘要", "ABSTRACT", "目录", "符号表", "参考文献", ACHIEVEMENTS, "致谢"]
        positions = []
        for title in required:
            choices = [i for i, text in enumerate(compact) if text.upper() == title.upper() or title == ACHIEVEMENTS and text.startswith(ACHIEVEMENTS)]
            if not choices:
                problem(errors, "missing-part", f"缺少部分：{title}")
            else:
                positions.append(choices[0])
        if positions != sorted(positions):
            problem(errors, "part-order", "前后置部分顺序与学校规范不一致。")
        h1 = [p for p in paragraphs if extract_style_id(p) == heading_styles[1]
              and not is_front_matter_title(para_text(p)) and not is_back_matter_title(para_text(p))]
        if not h1:
            problem(errors, "no-body-chapters", "未检测到正文一级章标题。")
        for p in h1:
            if not re.match(r"^第[一二三四五六七八九十百]+章\s+\S", para_text(p)):
                problem(errors, "chapter-number", f"章标题未使用中文章序及间隔：{para_text(p)[:60]}")
        active, area = False, ""
        for p, text, ct in zip(paragraphs, texts, compact):
            if ct == "摘要":
                active = True
            if not active or not text:
                continue
            if is_front_matter_title(text) or is_back_matter_title(text):
                area = ct
                key = "abstractTitleEn" if ct.upper() == "ABSTRACT" else "heading1"
            elif extract_style_id(p) in heading_styles.values():
                level = next(k for k, v in heading_styles.items() if v == extract_style_id(p))
                key = f"heading{level}"
                if level == 1:
                    area = "body"
            elif extract_style_id(p) in {"USSTBackHeading2", "USSTBackHeading3"}:
                key = "heading2" if extract_style_id(p).endswith("2") else "heading3"
            elif ct.startswith("关键词："):
                key = "keywordsZh"
            elif re.match(r"^Key\s*Words?\s*[:：]", text, re.I):
                key = "keywordsEn"
            elif caption_kind(p):
                key = "captionFigure" if caption_kind(p) == "figure" else "captionTable"
                if not re.match(r"^[图表]\s+[A-Z0-9]+\.\d+　\S", text):
                    problem(errors, "caption-number", f"图表题编号或名称间隔不符：{text[:60]}")
            elif p.find(".//m:oMath", NS) is not None:
                key = "equation" if p.find(".//w:tab", NS) is not None else "inlineMathParagraph"
                if key == "equation" and not re.search(r"（(?:\d+\.\d+|[A-Z]-\d+)）$", text):
                    problem(errors, "equation-number", f"公式右端编号缺失或分隔符不符：{text[:60]}")
            elif p.find(".//w:drawing", NS) is not None or "在此处插入图" in text:
                key = "figure"
            elif area in {"参考文献", ACHIEVEMENTS}:
                key = "reference"
            elif area == "目录":
                key = "toc"
            else:
                key = "body"
            if key == "equation":
                config = {**STYLES[key], "alignment": "left"}
            else:
                config = STYLES[key]
            inspect_format(p, config, key, errors)
        for p in body.findall("w:tbl//w:p", NS):
            inspect_format(p, STYLES["tableCell"], "表格单元格", errors)
        for title, lang in (("摘要", "zh"), ("ABSTRACT", "en")):
            if title not in compact:
                continue
            start = compact.index(title) + 1
            content, keywords = [], []
            for p in paragraphs[start:]:
                t = para_text(p).strip()
                if is_front_matter_title(t) or is_back_matter_title(t) or extract_style_id(p) == heading_styles[1]:
                    break
                if lang == "zh" and t.startswith("关键词："):
                    keywords = t.split("：", 1)[1].split()
                elif lang == "en" and re.match(r"^Key\s*Words?\s*[:：]", t, re.I):
                    keywords = [x.strip() for x in re.split(r"[:：]", t, 1)[1].split(",") if x.strip()]
                else:
                    content.append(t)
            count = len(re.findall(r"[\u4e00-\u9fff]", "".join(content))) if lang == "zh" else len(re.findall(r"\b[A-Za-z]+(?:[-'][A-Za-z]+)*\b", " ".join(content)))
            if count < 500:
                problem(warnings, "abstract-length", f"{title}约{count}{'汉字' if lang == 'zh' else '词'}，一般应不少于500。")
            if not 3 <= len(keywords) <= 8:
                problem(warnings, "keyword-count", f"{title}关键词{len(keywords)}个，应为3–8个。")
        bookmarks = set(document.xpath(".//w:bookmarkStart/@w:name", namespaces=NS))
        citations = re.findall(r"\bREF\s+(_Ref\d+)", " ".join(document.xpath(".//w:instrText/text()", namespaces=NS)))
        for bookmark in set(citations):
            if bookmark not in bookmarks:
                problem(errors, "broken-citation", f"文献引用找不到书签：{bookmark}")
        if "参考文献" in compact:
            in_refs = False
            entries = []
            for p in paragraphs:
                t = para_text(p).strip()
                if re.sub(r"\s+", "", t) == "参考文献":
                    in_refs = True
                    continue
                if in_refs and is_back_matter_title(t):
                    break
                if in_refs and t and "待补" not in t:
                    entries.append(p)
            managed = [name for p in entries for name in p.xpath("w:bookmarkStart/@w:name", namespaces=NS) if name.startswith("_Ref")]
            first_use = list(dict.fromkeys(citations))
            if entries and not managed:
                problem(warnings, "unmanaged-bibliography", "保留了未托管的原书目，正文静态引文与书目顺序需人工核对。")
            elif managed != first_use:
                problem(errors, "bibliography-order", "托管书目与正文首次引用顺序不一致或含未引用条目。")
        for run in document.findall(".//w:r", NS):
            t = "".join(run.xpath("w:instrText/text()", namespaces=NS))
            if re.search(r"\bREF\s+_Ref", t):
                align = run.find("w:rPr/w:vertAlign", NS)
                if align is None or align.get(tag("val")) != "superscript":
                    problem(errors, "citation-not-superscript", "正文数字文献引用不是上标。")
        if re.search(r"\[\[|待补|待确认|在此处插入图|需要修复|\bPending\b|\bpending\b", alltext):
            problem(warnings, "unfinished-content", "文档含待补、待修复或未解析占位符，不能视为正式提交稿。")
        if "docProps/core.xml" in z.namelist() and b"USST_DRAFT_SKELETON" in z.read("docProps/core.xml"):
            problem(warnings, "working-skeleton", "文档源于非官方工作骨架；须核验并替换官方前置文件。")
    state_path = project / "09_state/project_state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        thesis = state.get("thesis", {})
        if len(thesis.get("title", "")) > 30:
            problem(warnings, "title-length", "中文题目超过一般30字，需核对。")
        if len(thesis.get("titleEn", "").split()) > 30:
            problem(warnings, "english-title-length", "英文题目超过一般30词，需核对。")
        if not state.get("template", {}).get("officialFrontMatterVerified"):
            problem(warnings, "official-front-pending", "项目尚未记录官方封面、内封面、版权授权及声明已核验。")
    report = {"docx": str(docx), "profile": RULES["id"], "errors": errors, "warnings": warnings,
              "manual_checks": MANUAL, "automated_checks_passed": not errors,
              "submission_ready": False}
    out = project / "09_state/usst_compliance_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def inspect_format(p, config, label, errors):
    """Generated output has explicit properties; absent properties require manual normalization."""
    expected = (("jc", "val", config.get("alignment", "both")),
                ("spacing", "line", str(config.get("line", 400))),
                ("spacing", "lineRule", config.get("lineRule", "exact")),
                ("spacing", "before", str(config.get("spaceBefore", 0))),
                ("spacing", "after", str(config.get("spaceAfter", 0))))
    bad = []
    for name, attr, value in expected:
        node = p.find(f"w:pPr/w:{name}", NS)
        if node is None or node.get(tag(attr)) != value:
            bad.append(f"{name}.{attr}")
    ind = p.find("w:pPr/w:ind", NS)
    if ind is None or ind.get(tag("firstLineChars"), "0") != str(config.get("firstLineChars", 0)):
        bad.append("first-line-indent")
    for run in p.findall(".//w:r", NS):
        if run.find("w:t", NS) is None:
            continue
        font = run.find("w:rPr/w:rFonts", NS)
        size = run.find("w:rPr/w:sz", NS)
        if font is None or font.get(tag("eastAsia")) != config["fontFamilyCI"] or font.get(tag("ascii")) != "Times New Roman":
            bad.append("font")
        if size is None or size.get(tag("val")) != str(config["fontSize"]):
            bad.append("font-size")
        bold = run.find("w:rPr/w:b", NS)
        if config.get("bold") and (bold is None or bold.get(tag("val"), "1") in {"0", "off", "false"}):
            bad.append("bold")
    if bad:
        item = {"code": "paragraph-format", "message": f"{label}格式待修正({','.join(sorted(set(bad)))})：{para_text(p)[:45]}"}
        if item not in errors:
            errors.append(item)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project_dir")
    ap.add_argument("--docx", required=True)
    ap.add_argument("--strict", action="store_true", help="将待核对警告也视为失败")
    args = ap.parse_args(argv)
    report = check(args.project_dir, args.docx)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["errors"] or args.strict and report["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

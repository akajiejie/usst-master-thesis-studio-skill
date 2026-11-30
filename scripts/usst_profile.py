"""USST master's formatting, sourced from the bundled 2018 regulations."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import re

from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
RULES = json.loads((ROOT / "assets/usst_master_rules.json").read_text(encoding="utf-8"))
STYLES = RULES["styleSettings"]
ACHIEVEMENTS = "在读期间公开发表的论文和承担科研项目及取得成果"


def tag(name):
    return f"{{{W}}}{name}"


def child(parent, name):
    found = parent.find(tag(name))
    return found if found is not None else etree.SubElement(parent, tag(name))


def values(parent, name, **attrs):
    node = child(parent, name)
    for key, value in attrs.items():
        node.set(tag(key), str(value))
    return node


def format_element(element, config):
    """Use direct properties to override inherited foreign-template formatting."""
    if not config:
        return
    paragraphs = [element] if element.tag == tag("p") else element.findall(".//w:p", NS)
    for p in paragraphs:
        pr = child(p, "pPr")
        p.remove(pr)
        p.insert(0, pr)
        values(pr, "jc", val=config.get("alignment", "both"))
        spacing = values(pr, "spacing", line=config.get("line", 400),
                         lineRule=config.get("lineRule", "exact"),
                         before=config.get("spaceBefore", 0), after=config.get("spaceAfter", 0))
        for attr in ("beforeAutospacing", "afterAutospacing", "beforeLines", "afterLines"):
            spacing.attrib.pop(tag(attr), None)
        ind = child(pr, "ind")
        for attr in ("firstLine", "hanging", "hangingChars", "left", "right", "leftChars", "rightChars"):
            ind.attrib.pop(tag(attr), None)
        ind.set(tag("firstLineChars"), str(config.get("firstLineChars", 0)))
        if config.get("left") is not None:
            ind.set(tag("left"), str(config["left"]))
        if config.get("hanging") is not None:
            ind.attrib.pop(tag("firstLineChars"), None)
            ind.set(tag("hanging"), str(config["hanging"]))
        values(pr, "keepNext", val="1" if config.get("keepNext") else "0")
        values(pr, "keepLines", val="1")
        values(pr, "snapToGrid", val="0")
    for run in element.findall(".//w:r", NS):
        pr = child(run, "rPr")
        run.remove(pr)
        run.insert(0, pr)
        fonts = child(pr, "rFonts")
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(tag(attr), None)
        fonts.set(tag("ascii"), config.get("fontFamilyAscii", "Times New Roman"))
        fonts.set(tag("hAnsi"), config.get("fontFamilyAscii", "Times New Roman"))
        fonts.set(tag("eastAsia"), config.get("fontFamilyCI", "宋体"))
        values(pr, "sz", val=config.get("fontSize", 24))
        values(pr, "szCs", val=config.get("fontSize", 24))
        values(pr, "b", val="1" if config.get("bold") else "0")
        values(pr, "color", val="000000")


def default_settings():
    return deepcopy(STYLES)


def prepare_numeric_references(state):
    """Resolve stable source IDs to first-use display order on an export-only copy."""
    from word_xml_core import flatten_chapters
    refs = state.get("references") or []
    by_id = {}
    for ref in refs:
        key = int(ref["id"])
        if key <= 0 or key in by_id:
            raise ValueError(f"参考文献ID必须为唯一正整数：{key}")
        by_id[key] = ref
    mapping = {}
    for node in flatten_chapters(state.get("thesis", {}).get("chapters") or []):
        def replace(match):
            source_id = int(match.group(1))
            if source_id not in by_id:
                raise ValueError(f"引用ID {source_id} 缺少参考文献条目；请补齐或改为待检索占位符")
            mapping.setdefault(source_id, len(mapping) + 1)
            return f"[[REF:{mapping[source_id]}]]"
        node["content"] = re.sub(r"\[\[REF:(\d+)\]\]", replace, node.get("content") or "")
    state["references"] = [{**by_id[source], "sourceId": source, "id": display} for source, display in mapping.items()]


def apply_document_profile(root, settings=None):
    """Apply paragraph-level exceptions after content is written; preserve cover art."""
    from word_xml_core import (NS as ALL_NS, get_body, get_styles_root, build_heading_styles,
                               para_text, extract_style_id, is_back_matter_title,
                               is_front_matter_title, has_omml, has_image_like,
                               caption_kind, get_pkg_part, get_part_xml_root)
    configs = deepcopy(STYLES)
    for key, value in (settings or {}).items():
        if key in configs and isinstance(value, dict) and isinstance(configs[key], dict):
            configs[key].update(value)
    body = get_body(root)
    headings = build_heading_styles(get_styles_root(root))
    active = False
    area = ""
    for p in body.findall("w:p", ALL_NS):
        text = para_text(p).strip()
        compact = re.sub(r"\s+", "", text)
        if compact == "摘要":
            active = True
        if not active:
            continue
        sid = extract_style_id(p)
        if is_front_matter_title(text) or is_back_matter_title(text):
            area = compact
            key = "abstractTitleEn" if compact.upper() == "ABSTRACT" else "heading1"
        elif sid in headings.values():
            key = "heading" + str(next(k for k, v in headings.items() if v == sid))
            if key == "heading1":
                area = "body"
                values(child(p, "pPr"), "pageBreakBefore", val="1")
        elif sid in {"USSTBackHeading2", "USSTBackHeading3"}:
            key = "heading2" if sid.endswith("2") else "heading3"
        elif text.startswith("关键词："):
            key = "keywordsZh"
        elif re.match(r"^(Key\s*Words?|Keywords)\s*[:：]", text, re.I):
            key = "keywordsEn"
        elif caption_kind(p):
            key = "captionFigure" if caption_kind(p) == "figure" else "captionTable"
        elif has_omml(p):
            key = "equation" if p.find(".//w:tab", ALL_NS) is not None else "inlineMathParagraph"
        elif has_image_like(p) or "在此处插入图" in text:
            key = "figure"
        elif area in {"参考文献", ACHIEVEMENTS}:
            key = "reference"
        elif area == "目录":
            key = "toc"
        elif text.startswith("资料来源") or text.startswith("数据来源"):
            key = "tableSource"
        else:
            key = "body"
        format_element(p, configs[key])
        if key == "equation":
            # Center/right tab stops position formula and number independently.
            values(child(p, "pPr"), "jc", val="left")
    for table in body.findall("w:tbl", ALL_NS):
        format_element(table, configs["tableCell"])
    page = RULES["page"]
    for sect in body.findall(".//w:sectPr", ALL_NS):
        values(sect, "pgSz", w=page["width"], h=page["height"])
        values(sect, "pgMar", **{k: page[k] for k in ("top", "bottom", "left", "right", "header", "footer")})
        kind = sect.find("w:type", ALL_NS)
        if kind is not None and kind.get(tag("val")) in {"oddPage", "evenPage"}:
            kind.set(tag("val"), "nextPage")
    settings = get_part_xml_root(get_pkg_part(root, "/word/settings.xml"))
    if settings is not None:
        values(settings, "evenAndOddHeaders", val="1")
    # Keep each section's static title / STYLEREF cache, rather than assigning ch. 1 everywhere.
    for part in root.findall("pkg:part", ALL_NS):
        name = part.get("{" + ALL_NS["pkg"] + "}name", "")
        if not re.match(r"/word/(header|footer)\d+\.xml$", name):
            continue
        xml = get_part_xml_root(part)
        if xml is None:
            continue
        for p in xml.findall("w:p", ALL_NS):
            format_element(p, configs["footer" if "footer" in name else "header"])


def write_back_matter(root, project, protos, settings):
    """Replace only supplied back-matter sections and insert optional lettered appendices."""
    from word_xml_core import (get_body, para_text, is_section_break_node, is_back_matter_title,
                               clone_para_with_text, create_content_nodes, strip_heading_numbering,
                               first_present)
    body = get_body(root)
    project = Path(project)
    for filename, title in (("symbols.md", "符号表"), ("achievements.md", ACHIEVEMENTS),
                            ("acknowledgements.md", "致谢")):
        path = project / "11_back_matter" / filename
        if not path.exists():
            continue
        header = next((p for p in body.findall("w:p", NS) if re.sub(r"\s+", "", para_text(p)) == title), None)
        if header is None:
            raise ValueError(f"模板缺少后置部分：{title}；请使用 USST 骨架或补齐官方模板")
        i = body.index(header) + 1
        while i < len(body):
            node = body[i]
            if is_section_break_node(node) or node.tag == tag("p") and is_back_matter_title(para_text(node)):
                break
            body.remove(node)
        text = strip_navigation(path.read_text(encoding="utf-8"))
        for offset, node in enumerate(back_content_nodes(text, protos, 0, settings)):
            body.insert(body.index(header) + 1 + offset, node)
    appendices = sorted((project / "11_back_matter").glob("appendix_[A-Z].md"))
    if not appendices:
        return
    anchor = next((p for p in body.findall("w:p", NS) if is_back_matter_title(para_text(p)) and para_text(p).startswith("在读期间")), None)
    existing = next((p for p in body.findall("w:p", NS) if para_text(p).strip().startswith("附录")), None)
    if existing is not None:
        i = body.index(existing)
        while i < len(body) and body[i] is not anchor:
            body.remove(body[i])
    if anchor is None:
        raise ValueError("模板缺少成果一览位置，无法安全插入附录")
    from word_xml_core import section_properties
    before = list(body)[:body.index(anchor)]
    prior = next((section_properties(n) for n in reversed(before) if is_section_break_node(n)), None)
    if prior is None:
        raise ValueError("附录插入位置缺少分节边界，请核对官方模板")
    for path in appendices:
        letter = path.stem[-1]
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = lines[0].lstrip("# ") if lines and lines[0].startswith("# ") else f"附录 {letter}　待补标题"
        heading = clone_para_with_text(first_present(protos.h1, protos.normal), title)
        values(child(heading, "pPr"), "pStyle", val="USSTBackTitle")
        values(child(heading, "pPr"), "numPr")
        num = heading.find("w:pPr/w:numPr", NS)
        values(num, "numId", val=0)
        if re.search(r"\[\[REF:", raw):
            raise ValueError("附录参考文献须独立编号；当前请在Word中人工整理附录引文与书目，不使用正文REF自动写回")
        from word_xml_core import render_visual_references_for_chapter
        chapter = {"content": strip_navigation(raw), "subsections": []}
        render_visual_references_for_chapter(chapter, letter)
        nodes = [heading] + back_content_nodes(chapter["content"], protos, letter, settings)
        boundary = etree.Element(tag("p"))
        sect = deepcopy(prior)
        for num in list(sect.findall("w:pgNumType", NS)):
            num.attrib.pop(tag("start"), None)
        for ref in list(sect.findall("w:headerReference", NS)):
            if ref.get(tag("type")) == "default":
                sect.remove(ref)
        rid = add_static_header(root, title)
        ref = etree.Element(tag("headerReference"))
        ref.set(tag("type"), "default")
        from word_xml_core import R_NS
        ref.set("{" + R_NS + "}id", rid)
        sect.insert(0, ref)
        child(boundary, "pPr").append(sect)
        nodes.append(boundary)
        for node in nodes:
            body.insert(body.index(anchor) if anchor is not None else len(body)-1, node)


def back_content_nodes(text, protos, index, settings):
    from word_xml_core import create_content_nodes, clone_para_with_text, first_present
    nodes, counters = [], {"fig": 0, "tbl": 0, "eq": 0}
    for chunk in re.split(r"(?=^#{2,3} )", text, flags=re.M):
        match = re.match(r"^(#{2,3}) (.+)\n?", chunk)
        if match:
            p = clone_para_with_text(first_present(protos.normal, protos.h1), match.group(2).strip())
            format_element(p, STYLES["heading2" if len(match.group(1)) == 2 else "heading3"])
            # Back-matter subdivisions must not inherit a numbered body heading style.
            values(child(p, "pPr"), "pStyle", val="USSTBackHeading2" if len(match.group(1)) == 2 else "USSTBackHeading3")
            values(child(p, "pPr"), "outlineLvl", val="9")
            nodes.append(p)
            chunk = chunk[match.end():]
        nodes.extend(create_content_nodes(chunk.strip(), protos, index, counters, settings))
    return nodes


def add_static_header(root, text):
    from word_xml_core import (PKG_NS, R_NS, RELS_NS, get_pkg_part, get_part_xml_root,
                               get_attr, qn)
    names = {part.get(qn(PKG_NS, "name")) for part in root}
    n = 1
    while f"/word/header{n}.xml" in names:
        n += 1
    part = etree.SubElement(root, qn(PKG_NS, "part"))
    part.set(qn(PKG_NS, "name"), f"/word/header{n}.xml")
    part.set(qn(PKG_NS, "contentType"), "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml")
    xml = etree.SubElement(part, qn(PKG_NS, "xmlData"))
    header = etree.SubElement(xml, tag("hdr"))
    p = etree.SubElement(header, tag("p"))
    r = etree.SubElement(p, tag("r"))
    etree.SubElement(r, tag("t")).text = text
    format_element(p, STYLES["header"])
    rels = get_part_xml_root(get_pkg_part(root, "/word/_rels/document.xml.rels"))
    ids = {node.get("Id") for node in rels}
    n_rid = 1
    while f"rId{n_rid}" in ids:
        n_rid += 1
    rel = etree.SubElement(rels, qn(RELS_NS, "Relationship"))
    rel.set("Id", f"rId{n_rid}")
    rel.set("Type", R_NS + "/header")
    rel.set("Target", f"header{n}.xml")
    return f"rId{n_rid}"


def strip_navigation(text):
    return re.sub(r"\A\s*# [^\n]*\n?", "", text).strip()

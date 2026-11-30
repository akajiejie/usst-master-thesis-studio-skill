"""Build a regulation-based working skeleton, never an official cover/declaration."""
from __future__ import annotations

import argparse
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Twips

from usst_profile import RULES, STYLES, ACHIEVEMENTS, format_element


def field(p, code, cached):
    for kind, text in (("begin", ""), ("instruction", code), ("separate", ""), ("result", cached), ("end", "")):
        run = p.add_run()
        if kind in {"begin", "separate", "end"}:
            node = OxmlElement("w:fldChar")
            node.set(qn("w:fldCharType"), kind)
            if kind == "begin":
                node.set(qn("w:dirty"), "true")
        else:
            node = OxmlElement("w:instrText" if kind == "instruction" else "w:t")
            node.set(qn("xml:space"), "preserve")
            node.text = text
        run._r.append(node)


def configure_section(section, title=None, body=False, restart=False):
    page = RULES["page"]
    section.page_width, section.page_height = Twips(page["width"]), Twips(page["height"])
    for key, attr in (("top", "top_margin"), ("bottom", "bottom_margin"), ("left", "left_margin"),
                      ("right", "right_margin"), ("header", "header_distance"), ("footer", "footer_distance")):
        setattr(section, attr, Twips(page[key]))
    for obj in (section.header, section.even_page_header, section.footer, section.even_page_footer):
        obj.is_linked_to_previous = False
        for p in obj.paragraphs:
            p.clear()
    if title:
        p = section.header.paragraphs[0]
        if body:
            field(p, ' STYLEREF "Heading 1" ', title)
        else:
            p.add_run(title)
        format_element(p._p, STYLES["header"])
        p = section.even_page_header.paragraphs[0]
        p.add_run("上海理工大学硕士学位论文")
        format_element(p._p, STYLES["header"])
        for footer in (section.footer, section.even_page_footer):
            p = footer.paragraphs[0]
            field(p, " PAGE ", "1")
            format_element(p._p, STYLES["footer"])
    for old in list(section._sectPr.findall(qn("w:pgNumType"))):
        section._sectPr.remove(old)
    if restart or title == "摘要":
        num = OxmlElement("w:pgNumType")
        num.set(qn("w:fmt"), "decimal")
        num.set(qn("w:start"), "1")
        section._sectPr.append(num)


def build_template(output):
    output = Path(output).resolve()
    if output.exists():
        raise ValueError(f"Refusing to overwrite template: {output}")
    document = Document()
    document.settings.odd_and_even_pages_header_footer = True
    document.core_properties.title = "上海理工大学硕士论文工作骨架"
    document.core_properties.subject = "依据2018年修订版规范生成，官方前置文件待补"
    document.core_properties.keywords = "USST_DRAFT_SKELETON"
    styles = document.styles
    for border in list(styles.element.findall(".//" + qn("w:pBdr"))):
        border.getparent().remove(border)
    for color in styles.element.findall(".//" + qn("w:color")):
        color.attrib.clear()
        color.set(qn("w:val"), "000000")
    for name, key, outline in (("Normal", "body", None), ("Heading 1", "heading1", 0),
                               ("Heading 2", "heading2", 1), ("Heading 3", "heading3", 2),
                               ("USSTFrontTitle", "heading1", 9), ("USSTBackTitle", "heading1", 0),
                               ("USSTBackHeading2", "heading2", 9), ("USSTBackHeading3", "heading3", 9),
                               ("USSTReference", "reference", 9), ("USSTCaption", "captionFigure", 9)):
        style = styles[name] if name in styles else styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        # Use a synthetic paragraph to create the same OOXML formatting properties.
        from lxml import etree
        from usst_profile import tag
        p = etree.Element(tag("p"))
        etree.SubElement(p, tag("r"))
        format_element(p, STYLES[key])
        for part in ("pPr", "rPr"):
            prior = style.element.find(qn("w:" + part))
            if prior is not None:
                style.element.remove(prior)
            prop = p.find(qn("w:" + part)) if part == "pPr" else p.find(".//" + qn("w:rPr"))
            style.element.append(prop)
        if outline is not None:
            node = OxmlElement("w:outlineLvl")
            node.set(qn("w:val"), str(outline))
            style.element.get_or_add_pPr().append(node)
        if name == "Heading 1":
            style.paragraph_format.page_break_before = True
    for i in range(1, 4):
        name = f"TOC {i}"
        style = styles[name] if name in styles else styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.font.name = "Times New Roman"
        style.font.size = Twips(240)
        style.paragraph_format.left_indent = Twips((i - 1) * 240)
    configure_section(document.sections[0])

    def para(text, style="Normal", config=None):
        p = document.add_paragraph(text, style)
        if config:
            format_element(p._p, STYLES[config])
        return p

    def section(title, front=False, body=False, restart=False):
        s = document.add_section(WD_SECTION_START.NEW_PAGE)
        configure_section(s, title, body, restart)
        para(title, "Heading 1" if body else "USSTFrontTitle" if front else "USSTBackTitle",
             "abstractTitleEn" if title == "ABSTRACT" else "heading1")

    for i, label in enumerate(("外封面", "中文内封面", "英文内封面", "学位论文版权使用授权书及声明")):
        if i:
            s = document.add_section(WD_SECTION_START.NEW_PAGE)
            configure_section(s)
        para("上海理工大学硕士论文工作骨架" if i == 0 else label, "Title", "heading1")
        para(f"待补官方材料：{label}。本页仅标明位置，不含学校正式格式或声明正文。")
        para("请以学院或研究生院提供的正式材料替换本页后再提交论文。")
    section("摘要", front=True)
    para("待补充：依据已完成的真实研究撰写中文摘要，一般不少于500字。")
    para("关键词：待补充", config="keywordsZh")
    section("ABSTRACT", front=True)
    para("Pending: write an English abstract based on the completed research, normally at least 500 words.")
    para("Key Words: pending", config="keywordsEn")
    section("目录", front=True)
    p = document.add_paragraph()
    field(p, ' TOC \\o "1-3" \\h \\z \\u ', "请在Word中更新整个目录；从第一章起列出正文及后置内容。")
    section("第一章　引言", body=True, restart=True)
    para("待补充：本工作骨架只规定格式，不包含研究结论。")
    para("1.1　研究背景", "Heading 2")
    para("待补充：请结合研究材料撰写。")
    para("1.1.1　问题范围", "Heading 3")
    para("待补充：界定研究问题。")
    section("符号表")
    para("待补充：列出符号、含义和单位。")
    section("参考文献")
    para("待补充：只列正文实际引用的真实文献。", "USSTReference")
    section(ACHIEVEMENTS)
    para("待补充：据实列出论文、专利及科研项目；无相关成果时按学院要求处理。")
    section("致谢")
    para("待补充：感谢实际给予帮助的人士与单位，一般不超过一页。")
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    document.settings.element.append(update)
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output_docx")
    print(build_template(ap.parse_args().output_docx))

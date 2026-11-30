from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil

from flat_opc_converter import docx_to_flat_opc_xml
from word_xml_core import default_outline, parse_template_xml, write_state
from usst_profile import RULES, default_settings

SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = SKILL_ROOT / "templates"
DIRS = ["00_project", "01_template", "02_front_matter", "03_chapters", "04_figures", "05_tables",
        "06_code", "07_data", "08_refs", "09_state", "10_output", "11_back_matter"]


def init_workspace(project_dir, template=None, force=False, import_content=False):
    project = Path(project_dir).resolve()
    if project == SKILL_ROOT or project in SKILL_ROOT.parents:
        raise SystemExit("请使用独立论文目录，不能在skill目录或其父目录初始化。")
    if project.exists() and any(project.iterdir()) and not force:
        raise SystemExit(f"项目目录非空；请新建目录，或用--force仅补齐缺失文件：{project}")
    src = Path(template).resolve() if template else SKILL_ROOT / "examples/USST_Master_Template.docx"
    if not src.is_file() or src.suffix.lower() != ".docx":
        raise SystemExit(f"未找到DOCX模板：{src}")
    for rel in DIRS:
        (project / rel).mkdir(parents=True, exist_ok=True)
    for name, dest in (("project_manifest.md", "00_project"), ("thesis_master_index.md", "00_project"),
                       ("figures_manifest.md", "04_figures"), ("tables_manifest.md", "05_tables"),
                       ("code_manifest.md", "06_code"), ("data_manifest.md", "07_data")):
        target = project / dest / name
        if not target.exists():
            shutil.copy(TEMPLATES / name, target)
    for name, text in (("writing_progress.md", "# 写作进度\n\n- 已初始化上海理工大学硕士论文工作区。\n"),
                       ("decisions_log.md", "# 决策记录\n\n- 格式依据为随附2018年修订版，当前有效性待与学院核对。\n")):
        target = project / "00_project" / name
        if not target.exists():
            target.write_text(text, encoding="utf-8")
    original = project / "01_template/original_template.docx"
    if not original.exists():
        shutil.copy(src, original)
    template_xml = project / "01_template/template.flat.xml"
    if not template_xml.exists():
        docx_to_flat_opc_xml(original, template_xml)
    parsed = parse_template_xml(template_xml)
    parsed_path = project / "09_state/parsed_structure.json"
    if not parsed_path.exists():
        parsed_path.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
    state_path = project / "09_state/project_state.json"
    if not state_path.exists():
        state = {
            "version": "2.0", "timestamp": datetime.now().isoformat(), "step": "initialized",
            "institution": "上海理工大学", "degree": "硕士", "formatProfile": RULES["id"],
            "regulationSource": RULES["source"], "citationSystem": "numeric",
            "template": {"source": str(src), "kind": "user-provided" if template else "working-skeleton",
                         "officialFrontMatterVerified": False},
            "thesis": {"title": "未命名硕士论文", "titleEn": "", "keywordsZh": [], "keywordsEn": [],
                       "chapters": (parsed.get("chapters") or default_outline()) if import_content else default_outline()},
            "references": [], "styleSettings": default_settings(),
        }
        write_state(project, state)
    print(project)
    return project


def main(argv=None):
    ap = argparse.ArgumentParser(description="初始化上海理工大学硕士论文工作区；保留已有文件。")
    ap.add_argument("project_dir")
    ap.add_argument("--template", help="用户提供的官方模板或已有论文；默认USST工作骨架")
    ap.add_argument("--force", action="store_true", help="仅补齐缺失文件，不覆盖模板、状态或已有正文")
    args = ap.parse_args(argv)
    init_workspace(args.project_dir, args.template, args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

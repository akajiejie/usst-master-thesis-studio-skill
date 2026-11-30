# 上海理工大学硕士论文写作 Skill

基于随附《博士、硕士研究生学位论文写作规范》（**2018 年修订版**）的硕士论文写作与 Word 排版工具。支持项目规划、依据真实材料撰写章节、提取已有 Word、管理文献和图表、从 Markdown 生成 DOCX，并报告格式问题与待补项。

本项目面向上海理工大学硕士论文写作，采用 Flat OPC 执行架构。格式依据按 PDF 原文定位，见 [规范对照](references/usst_requirements.md)。此版本是否适用于当前届次，需与学院正式要求核对。

## 使用

Skill 标识为 `usst-master-thesis`；安装到技能目录时请使用目录名 `usst-master-thesis`。读取入口为 `SKILL.md`；可用 `$usst-master-thesis` 发起论文规划、续写或格式整理。

Python 3.10+，安装本地工具依赖：

```bash
python -m pip install -r requirements.txt
```

在一个独立、空的论文目录中初始化。以下 `<skill_dir>` 与 `<project_dir>` 替换为各自的绝对路径：

```bash
python <skill_dir>/scripts/init_thesis_workspace.py <project_dir>
python <skill_dir>/scripts/generate_planning_files.py <project_dir>
```

默认使用 `examples/USST_Master_Template.docx`。有用户提供的官方 DOCX 模板时，在初始化命令中加入 `--template <official.docx>`。该入口只采用模板结构，不将样例正文作为研究事实。确需提取已有论文内容时，在另一空目录运行：

```bash
python <skill_dir>/scripts/reverse_parse_docx.py <new_project_dir> --docx <existing.docx>
```

编辑章节、摘要、前后置材料与 `09_state/project_state.json` 后导出：

```bash
python <skill_dir>/scripts/apply_markdown_to_xml.py <project_dir>
python <skill_dir>/scripts/build_new_docx.py <project_dir> --name thesis_draft_v1.docx
python <skill_dir>/scripts/validate_xml_docx.py <project_dir>
python <skill_dir>/scripts/check_usst_compliance.py <project_dir> --docx <project_dir>/10_output/thesis_draft_v1.docx
```

真实图片通过 `embed_figures_docx.py <input.docx> <new_output.docx> <figure1> ...` 嵌入。文件名与图题对应，按原长宽比缩放；不明确的匹配会报错。图表数据只取用户材料，缺失处保持待补，不填造示例实验结果。

检查报告保存在 `09_state/usst_compliance_report.json`，区分 errors、warnings 与 manual_checks。默认 errors 使命令失败；加 `--strict` 时 warnings 也使检查失败。JSON 中 `submission_ready=false` 表示自动检查不能替代正式模板核验、学术核验和最终分页复核。

## 文件组织

- `SKILL.md`、`agents/openai.yaml`：技能入口与发现信息。
- `references/usst_requirements.md`、原始 PDF：规则、页码依据及歧义说明。
- `assets/usst_master_rules.json`：可追溯的学校、学位、字体、段落和页面默认值；包含原 PDF 的 SHA-256。
- `assets/project_state.schema.json`：项目状态结构。
- `examples/USST_Master_Template.docx`、`scripts/create_usst_template.py`：可重建的本校工作骨架。
- `templates/`：项目事实、索引及资产清单模板。
- `scripts/`：初始化、提取、排版、图片、文献及合规检查。

论文工作区新增 `02_front_matter/` 和 `11_back_matter/`。摘要正文为 `abstract_zh.md` / `abstract_en.md`；关键词写入 state 的 `keywordsZh/keywordsEn`。后置文件为 `symbols.md`、`appendix_A.md` 等、`achievements.md`、`acknowledgements.md`。详细映射见 [XML 说明](references/xml_mapping_spec.md)。

## 规则与实现范围

默认 A4，页边距 3.5/2.5/3/3 cm；正文小四宋体、英文和数字 Times New Roman、固定 20 pt；章序为第一章、第二章，图表序为 1.1、1.2；偶数页眉为学校硕士论文名称。参考文献采用 GB/T 7714—2015，默认顺序编码，上标引用按首次出现排序；未解决的检索占位符不会变成虚构条目。

- **官方前置材料**：附带 Word 是依据 PDF 构建的工作骨架，不是校方官方模板。封面、内封面、授权书与声明使用待补位置页，必须替换为正式材料。
- **规范歧义**：目录按条文从第一章起列入，原文示例却列了摘要；正文图表公式用点号，附录公式例示为连字符。已分别记录，遇学院要求时按明确来源调整。
- **未规定事项**：不强制固定五章、总字数、文献数量/年代比例或前置页罗马数字。章首新页、前置页阿拉伯数字及三线表线宽属于实现约定。
- **人工路径**：著者出版年制、附录独立书目、复杂公式恢复、复杂多分节模板，以及最终续表、分页和域刷新需人工处理或专项扩展；未实现功能会明确提示。
- **源文件保护**：初始化 `--force` 只补缺失文件，反解析不删除已有目录；导出使用新文件名。已有静态文献或未托管书目保留原文并报告复核，避免在转换时丢失资料。
- **渲染**：最终在 Word 更新全部域并核对目录、奇偶页眉、页码、无空白页、图片/图题同页和致谢页数。预览环境须具备中文字体；替代字体的预览不能代替正式字体检查。


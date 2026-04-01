import io
import json
import os
import re
from datetime import datetime
from typing import Any, Iterable

from docx import Document
from docx.oxml import OxmlElement
from docx.enum.section import WD_SECTION_START
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Mm, Pt
from docx.shared import RGBColor
from openai import OpenAI
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm as rl_mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .config import DEFAULT_SETTINGS
from .storage import load_ai_config
from .utils import (
    extract_document_number,
    extract_issuing_authority,
    infer_document_type,
    LEGAL_DOCUMENT_TYPES,
    loads_streamed_json,
    normalize_structured,
    paragraph_level,
    text_to_preview_html,
)


PDF_FONT_NAME = "GovPdfFont"
PDF_FALLBACK_FONT_NAME = "STSong-Light"
PDF_FONT_CANDIDATES = (
    os.getenv("GOVPAGE_PDF_FONT"),
    r"C:\Windows\Fonts\msyh.ttf",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\simfang.ttf",
)


def resolve_ai_options(ai_options: dict[str, Any] | None = None) -> dict[str, str]:
    ai_options = ai_options or {}
    saved_config = load_ai_config()
    return {
        "api_key": (
            ai_options.get("apiKey")
            or ai_options.get("api_key")
            or saved_config.get("apiKey")
            or os.getenv("DEEPSEEK_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        ).strip(),
        "base_url": (
            ai_options.get("baseUrl")
            or ai_options.get("base_url")
            or saved_config.get("baseUrl")
            or os.getenv("AI_BASE_URL")
            or "https://api.deepseek.com"
        ).strip(),
        "model": (
            ai_options.get("model")
            or saved_config.get("model")
            or os.getenv("AI_MODEL")
            or "deepseek-chat"
        ).strip(),
    }


def build_openai_client(ai_options: dict[str, Any] | None = None) -> OpenAI | None:
    options = resolve_ai_options(ai_options)
    if not options["api_key"]:
        return None
    return OpenAI(api_key=options["api_key"], base_url=options["base_url"])


def verify_ai_connection(ai_options: dict[str, Any] | None = None) -> tuple[bool, str]:
    options = resolve_ai_options(ai_options)
    missing_fields = []
    if not options["model"]:
        missing_fields.append("服务名称")
    if not options["base_url"]:
        missing_fields.append("服务地址")
    if not options["api_key"]:
        missing_fields.append("访问口令")
    if missing_fields:
        return False, f"未填写完整的服务参数：缺少{'、'.join(missing_fields)}。"

    try:
        client = OpenAI(api_key=options["api_key"], base_url=options["base_url"])
    except Exception as exc:
        return False, f"创建客户端失败：{exc}"

    try:
        response = client.chat.completions.create(
            model=options["model"],
            messages=[{"role": "user", "content": "Please reply: Connection successful"}],
            temperature=0,
            max_tokens=10,
        )
        content = response.choices[0].message.content or ""
        return True, "连接成功"
    except Exception as exc:
        error_msg = str(exc)
        try:
            error_msg = error_msg.encode('utf-8', errors='replace').decode('utf-8')
        except:
            error_msg = "连接失败，请检查服务参数是否正确"
        return False, error_msg


def merge_settings(user_settings: dict[str, Any] | None) -> dict[str, Any]:
    settings = DEFAULT_SETTINGS.copy()
    if user_settings:
        settings.update(user_settings)
    return settings


def _normalize_date_text(raw_date: str) -> str:
    value = (raw_date or "").strip()
    if not value:
        return datetime.now().strftime("%Y年%m月%d日")
    if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$", value):
        year, month, day = re.split(r"[-/]", value)
        return f"{year}年{int(month)}月{int(day)}日"
    if re.match(r"^\d{4}年\d{1,2}月\d{1,2}$", value):
        return f"{value}日"
    return value


def fallback_structured_from_text(text: str, doc_options: dict[str, Any] | None = None) -> dict[str, Any]:
    doc_options = doc_options or {}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    description = " ".join(lines)
    extracted_title = ""
    extracted_authority = ""
    extracted_date = ""
    extracted_number = ""
    extracted_recipients = ""

    for line in lines:
        normalized_line = line.replace("：", ":")
        if normalized_line.startswith("标题:"):
            extracted_title = normalized_line.split(":", 1)[1].strip()
        elif re.match(r"^(发布单位|发文单位|落款单位|署名单位|发文机关):", normalized_line):
            extracted_authority = normalized_line.split(":", 1)[1].strip()
        elif re.match(r"^(发文日期|成文日期):", normalized_line):
            extracted_date = normalized_line.split(":", 1)[1].strip()
        elif re.match(r"^(发布文号|发文字号|文号):", normalized_line):
            extracted_number = normalized_line.split(":", 1)[1].strip()
        elif re.match(r"^(主送机关|主送单位):", normalized_line):
            extracted_recipients = normalized_line.split(":", 1)[1].strip()

    body_lines = []
    collecting = False
    for line in lines:
        if "正文内容要点" in line:
            collecting = True
            continue
        if "格式要求" in line:
            break
        if collecting and (
            re.match(r"^[一二三四五六七八九十]+、", line)
            or re.match(r"^（[一二三四五六七八九十]+）", line)
            or line.startswith("说明")
            or line.startswith("列出")
            or line.startswith("有效期")
        ):
            normalized_line = re.sub(r"^(说明|列出)", "", line).strip("：: ")
            if normalized_line:
                body_lines.append(normalized_line)

    if not body_lines:
        for line in lines:
            if re.match(r"^[一二三四五六七八九十]+、", line) or re.match(r"^（[一二三四五六七八九十]+）", line):
                body_lines.append(line)

    title = "关于有关工作的通知"
    if "公告" in description:
        title = "有关事项公告"
    elif "请示" in description:
        title = "关于有关事项的请示"
    elif "报告" in description:
        title = "关于有关情况的报告"
    elif any(keyword in description for keyword in ("会议", "总结", "召开", "部署", "培训")):
        title = "关于召开有关会议的通知"

    if extracted_title:
        title = extracted_title

    requested_type = doc_options.get("documentType") or ""
    if requested_type == "auto":
        requested_type = ""
    document_type = infer_document_type(title, requested_type)

    recipients = "各有关单位："
    if extracted_recipients:
        recipients = extracted_recipients
        if not recipients.endswith(("：", ":")):
            recipients = f"{recipients}："

    if not body_lines:
        body_lines = [
            "为做好有关工作，现将有关事项通知如下：",
            "一、准确把握工作要求。",
            "（一）认真做好前期准备。",
            "（二）按时完成材料报送。",
            "二、严格落实组织实施。",
            "请结合实际认真贯彻执行。",
        ]

    if body_lines and paragraph_level(body_lines[0]) == "body":
        lead = "为做好有关工作，现将有关事项通知如下："
        if document_type in {"公告", "通告", "公报"} or "公告" in title:
            lead = "现将有关事项公告如下："
        body_lines.insert(0, lead)

    issuing_authority = extracted_authority or extract_issuing_authority(text, title)
    document_number = extracted_number or extract_document_number(text, title)
    date_text = _normalize_date_text(extracted_date)

    return normalize_structured(
        {
            "title": title,
            "documentNumber": document_number,
            "documentType": document_type,
            "recipients": recipients,
            "body": body_lines,
            "attachments": [],
            "issuingAuthority": issuing_authority,
            "date": date_text,
            "suggestions": [
                "建议核对主送机关名称是否完整。",
                "建议确认成文日期、发文字号和附件信息是否准确。",
            ],
        },
        text,
    )


def document_to_html_and_text(file_stream: io.BytesIO) -> tuple[str, str]:
    doc = Document(file_stream)
    text_parts: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            text_parts.append(text)
    plain_text = "\n".join(text_parts)
    return text_to_preview_html(plain_text), plain_text


def _document_option_prompt(doc_options: dict[str, Any] | None = None) -> str:
    doc_options = doc_options or {}
    format_mode = doc_options.get("formatMode") or "official"
    requested_type = doc_options.get("documentType") or "auto"
    requested_type_text = (
        f"用户已指定文种为“{requested_type}”，必须严格使用该法定文种。"
        if requested_type != "auto"
        else f"请在以下15种法定公文中自行判断最合适文种：{'、'.join(LEGAL_DOCUMENT_TYPES)}。"
    )
    format_text = (
        "当前为红头文件模式，版式要素应体现版头、红色分隔线、发文字号、主体、版记的规范结构。"
        if format_mode == "redhead"
        else "当前为普通公文模式，保留法定公文结构和严肃版式，不强制加入红头版头。"
    )
    return requested_type_text + format_text


def _writing_system_prompt(doc_options: dict[str, Any] | None = None) -> str:
    return (
        "你是一名党政机关公文写作与格式整理助手。"
        "请根据用户提供的信息生成正式、完整、规范的结构化 JSON。"
        "如果用户已经给出标题、发布单位、发文字号、发文日期、主送机关、正文层级，必须优先保留。"
        "公告必须写成公告，通知必须写成通知，不得擅自更换文种。"
        "不要输出空泛套话，不要把用户原文机械照抄。"
        "正文及层级标题不要使用斜体表达。"
        + _document_option_prompt(doc_options)
        + "返回字段必须包含 title, documentNumber, documentType, recipients, body, attachments, issuingAuthority, date, suggestions。"
        "body 为数组，每项包含 level 和 text。只返回 JSON。"
    )


def _layout_system_prompt(doc_options: dict[str, Any] | None = None) -> str:
    return (
        "你是一名党政机关公文格式整理助手。"
        "请从输入文本中识别标题、发文字号、主送机关、正文层级、附件、落款单位和日期，"
        "必要时对口语化表达做规范化整理，但不要改变原意。"
        "正文及层级标题不要使用斜体表达。"
        + _document_option_prompt(doc_options)
        + "返回字段必须包含 title, documentNumber, documentType, recipients, body, attachments, issuingAuthority, date, suggestions。"
        "body 为数组，每项包含 level 和 text。只返回 JSON。"
    )


def generate_with_ai(
    prompt: str,
    ai_options: dict[str, Any] | None = None,
    doc_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    options = resolve_ai_options(ai_options)
    client = build_openai_client(options)
    if client is None:
        return fallback_structured_from_text(prompt, doc_options)

    response = client.chat.completions.create(
        model=options["model"],
        messages=[
            {"role": "system", "content": _writing_system_prompt(doc_options)},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
        response_format={"type": "json_object"},
    )
    return normalize_structured(json.loads(response.choices[0].message.content), prompt)


def analyze_with_ai(
    text: str,
    ai_options: dict[str, Any] | None = None,
    doc_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    options = resolve_ai_options(ai_options)
    client = build_openai_client(options)
    if client is None:
        return fallback_structured_from_text(text, doc_options)

    response = client.chat.completions.create(
        model=options["model"],
        messages=[
            {"role": "system", "content": _layout_system_prompt(doc_options)},
            {"role": "user", "content": text},
        ],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    return normalize_structured(json.loads(response.choices[0].message.content), text)


def stream_ai_json(messages: list[dict[str, str]], ai_options: dict[str, Any] | None = None) -> Iterable[dict[str, Any]]:
    options = resolve_ai_options(ai_options)
    client = build_openai_client(options)
    if client is None:
        return []
    return client.chat.completions.create(
        model=options["model"],
        messages=messages,
        temperature=0.2,
        stream=True,
    )


def try_collect_stream_json(messages: list[dict[str, str]], ai_options: dict[str, Any] | None = None) -> dict[str, Any] | None:
    chunks: list[str] = []
    for chunk in stream_ai_json(messages, ai_options):
        delta = getattr(chunk.choices[0].delta, "content", None)
        if delta:
            chunks.append(delta)
    if not chunks:
        return None
    try:
        return loads_streamed_json("".join(chunks))
    except json.JSONDecodeError:
        return None


def iter_stream_text(messages: list[dict[str, str]], ai_options: dict[str, Any] | None = None):
    for chunk in stream_ai_json(messages, ai_options):
        delta = getattr(chunk.choices[0].delta, "content", None)
        if delta:
            yield delta


def set_run_font(run, font_name: str, font_size: int):
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(font_size)


def set_paragraph_bottom_border(paragraph, color: str = "C52A2A", size: int = 12, space: int = 6):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)

    bottom = p_bdr.find(qn("w:bottom"))
    if bottom is None:
        bottom = OxmlElement("w:bottom")
        p_bdr.append(bottom)

    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), str(space))
    bottom.set(qn("w:color"), color)


def set_first_line_chars(paragraph_or_style, chars: int):
    chars = max(chars, 0) * 100
    p_format = paragraph_or_style.paragraph_format
    p_format.first_line_indent = 0
    p_pr = paragraph_or_style._element.get_or_add_pPr()
    ind = p_pr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        p_pr.append(ind)
    for attr_name in ("w:firstLine", "w:hanging", "w:start", "w:end", "w:left", "w:leftChars"):
        attr_key = qn(attr_name)
        if attr_key in ind.attrib:
            del ind.attrib[attr_key]
    ind.set(qn("w:firstLineChars"), str(chars))


def ensure_paragraph_style(doc: Document, style_name: str, settings: dict[str, Any], *, level: str):
    styles = doc.styles
    try:
        style = styles[style_name]
    except KeyError:
        style = styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH)

    p_format = style.paragraph_format
    p_format.line_spacing = Pt(settings["line_spacing"])

    font_name = settings["body_font"]
    font_size = settings["body_font_size"]
    if level == "level1":
        font_name = settings["level1_font"]
        font_size = settings["level1_font_size"]
    elif level == "level2":
        font_name = settings["level2_font"]
        font_size = settings["level2_font_size"]

    style.font.name = font_name
    style._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    style.font.size = Pt(font_size)
    style.font.bold = level == "level1"

    if level in {"body", "level3", "level4"}:
        set_first_line_chars(style, int(settings["paragraph_indent"]))
    else:
        p_format.first_line_indent = Pt(0)
        p_pr = style._element.get_or_add_pPr()
        ind = p_pr.find(qn("w:ind"))
        if ind is not None:
            for attr_name in ("w:firstLine", "w:firstLineChars", "w:hanging", "w:left", "w:leftChars"):
                attr_key = qn(attr_name)
                if attr_key in ind.attrib:
                    del ind.attrib[attr_key]
    return style


def _resolve_pdf_font_name() -> str:
    if PDF_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return PDF_FONT_NAME
    for font_path in PDF_FONT_CANDIDATES:
        if not font_path or not os.path.exists(font_path):
            continue
        try:
            pdfmetrics.registerFont(TTFont(PDF_FONT_NAME, font_path))
            return PDF_FONT_NAME
        except Exception:
            continue
    if PDF_FALLBACK_FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(PDF_FALLBACK_FONT_NAME))
    return PDF_FALLBACK_FONT_NAME


def _wrap_pdf_text(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    content = str(text or "")
    if not content:
        return [""]
    lines: list[str] = []
    current = ""
    for char in content:
        if char == "\n":
            lines.append(current)
            current = ""
            continue
        trial = current + char
        if current and pdfmetrics.stringWidth(trial, font_name, font_size) > max_width:
            lines.append(current)
            current = char
        else:
            current = trial
    lines.append(current)
    return lines or [""]


def _draw_pdf_lines(
    pdf: canvas.Canvas,
    lines: list[str],
    *,
    x_left: float,
    x_right: float,
    y_top: float,
    line_height: float,
    font_name: str,
    font_size: float,
    align: str = "left",
    first_line_indent: float = 0,
) -> float:
    page_bottom_limit = 20 * rl_mm
    current_y = y_top
    for index, line in enumerate(lines):
        if current_y < page_bottom_limit:
            pdf.showPage()
            current_y = pdf._pagesize[1] - 20 * rl_mm
            pdf.setFont(font_name, font_size)
        indent = first_line_indent if index == 0 else 0
        available_left = x_left + indent
        line_width = pdfmetrics.stringWidth(line, font_name, font_size)
        if align == "center":
            x = (x_left + x_right - line_width) / 2
        elif align == "right":
            x = x_right - line_width
        else:
            x = available_left
        pdf.drawString(x, current_y, line)
        current_y -= line_height
    return current_y


def generate_docx_bytes(structured: dict[str, Any], user_settings: dict[str, Any] | None = None) -> io.BytesIO:
    settings = merge_settings(user_settings)
    structured = normalize_structured(structured)

    doc = Document()
    body_style = ensure_paragraph_style(doc, "GovBody", settings, level="body")
    level1_style = ensure_paragraph_style(doc, "GovLevel1", settings, level="level1")
    level2_style = ensure_paragraph_style(doc, "GovLevel2", settings, level="level2")
    level3_style = ensure_paragraph_style(doc, "GovLevel3", settings, level="level3")
    level4_style = ensure_paragraph_style(doc, "GovLevel4", settings, level="level4")
    section = doc.sections[0]
    section.start_type = WD_SECTION_START.NEW_PAGE
    section.page_width = Mm(settings["page_width"])
    section.page_height = Mm(settings["page_height"])
    section.top_margin = Mm(settings["top_margin"])
    section.bottom_margin = Mm(settings["bottom_margin"])
    section.left_margin = Mm(settings["left_margin"])
    section.right_margin = Mm(settings["right_margin"])

    if settings.get("format_mode") == "redhead":
        header_para = doc.add_paragraph()
        header_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        header_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
        header_run = header_para.add_run(_header_mark(structured))
        set_run_font(header_run, settings["title_font"], min(settings["title_font_size"] + 2, 26))
        header_run.bold = True
        header_run.font.color.rgb = RGBColor(0xC5, 0x2A, 0x2A)

    if settings.get("format_mode") == "redhead":
        if structured["documentNumber"]:
            number_para = doc.add_paragraph()
            number_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            number_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
            number_run = number_para.add_run(structured["documentNumber"])
            set_run_font(number_run, settings["body_font"], settings["body_font_size"])

        separator_para = doc.add_paragraph()
        separator_para.paragraph_format.line_spacing = Pt(1)
        set_paragraph_bottom_border(separator_para)

        title_para = doc.add_paragraph()
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
        title_run = title_para.add_run(structured["title"])
        set_run_font(title_run, settings["title_font"], settings["title_font_size"])
        title_run.bold = True
    else:
        title_para = doc.add_paragraph()
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
        title_run = title_para.add_run(structured["title"])
        set_run_font(title_run, settings["title_font"], settings["title_font_size"])
        title_run.bold = True

        if structured["documentNumber"]:
            number_para = doc.add_paragraph()
            number_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            number_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
            number_run = number_para.add_run(structured["documentNumber"])
            set_run_font(number_run, settings["body_font"], settings["body_font_size"])

    recipients_para = doc.add_paragraph()
    recipients_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
    recipients_run = recipients_para.add_run(structured["recipients"])
    set_run_font(recipients_run, settings["body_font"], settings["body_font_size"])

    for item in structured["body"]:
        level = item.get("level", "body")
        style_map = {
            "body": body_style,
            "level1": level1_style,
            "level2": level2_style,
            "level3": level3_style,
            "level4": level4_style,
        }
        para = doc.add_paragraph(style=style_map.get(level, body_style))
        para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
        level = item.get("level", "body")
        run = para.add_run(item.get("text", ""))
        if level == "level1":
            set_run_font(run, settings["level1_font"], settings["level1_font_size"])
            run.bold = True
        elif level == "level2":
            set_run_font(run, settings["level2_font"], settings["level2_font_size"])
        else:
            set_run_font(run, settings["body_font"], settings["body_font_size"])

    if structured["attachments"]:
        attachment_para = doc.add_paragraph()
        attachment_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
        attachment_run = attachment_para.add_run(f"附件：{'；'.join(structured['attachments'])}")
        set_run_font(attachment_run, settings["body_font"], settings["body_font_size"])

    authority_para = doc.add_paragraph()
    authority_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    authority_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
    authority_run = authority_para.add_run(structured["issuingAuthority"])
    set_run_font(authority_run, settings["body_font"], settings["body_font_size"])

    date_para = doc.add_paragraph()
    date_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    date_para.paragraph_format.line_spacing = Pt(settings["line_spacing"])
    date_run = date_para.add_run(structured["date"])
    set_run_font(date_run, settings["body_font"], settings["body_font_size"])

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer


def render_structured_html(structured: dict[str, Any], user_settings: dict[str, Any] | None = None) -> str:
    settings = merge_settings(user_settings)
    structured = normalize_structured(structured)
    body_html = "".join(
        f"<p class='{item.get('level', 'body')}'>{item.get('text', '')}</p>"
        for item in structured["body"]
    )
    attachments = ""
    if structured["attachments"]:
        attachments = f"<p class='attachment-line'>附件：{'；'.join(structured['attachments'])}</p>"
    authority = f"<p class='authority'>{structured['issuingAuthority']}</p>"
    document_number = (
        f"<p class='document-number'>{structured['documentNumber']}</p>"
        if structured["documentNumber"]
        else ""
    )
    header_mark = (
        f"<div class='header-mark'>{_header_mark(structured)}</div>"
        if settings.get("format_mode") == "redhead"
        else ""
    )
    header_line = "<div class='header-line'></div>" if settings.get("format_mode") == "redhead" else ""
    return f"""
    <html>
      <head>
        <meta charset="utf-8" />
        <style>
          body {{
            font-family: "FangSong", "SimSun", serif;
            width: 156mm;
            margin: 37mm 26mm 35mm 28mm;
            color: #222;
            line-height: 1.75;
            font-size: {settings["body_font_size"]}pt;
          }}
          h1 {{
            text-align: center;
            font-size: {settings["title_font_size"]}pt;
            margin: 0 0 12pt;
          }}
          .header-mark {{
            margin-bottom: 12pt;
            text-align: center;
            color: #c52a2a;
            font-size: {min(settings["title_font_size"] + 2, 26)}pt;
            font-weight: 700;
          }}
          .header-line {{
            height: 1.2pt;
            margin: 0 0 24pt;
            background: #c52a2a;
          }}
          p {{
            margin: 0 0 8pt;
            text-indent: 2em;
          }}
          .document-number {{
            text-align: center;
            text-indent: 0;
            margin-bottom: 12pt;
          }}
          .level1 {{ font-weight: 700; text-indent: 0; }}
          .level2 {{ text-indent: 0; }}
          .recipient, .date, .attachment-line, .authority {{ text-indent: 0; }}
          .authority, .date {{ text-align: right; }}
          .authority {{ margin-top: 24pt; }}
        </style>
      </head>
      <body>
        {header_mark}
        {document_number + header_line + f'<h1>{structured["title"]}</h1>' if settings.get("format_mode") == "redhead" else f'<h1>{structured["title"]}</h1>' + document_number}
        <p class="recipient">{structured["recipients"]}</p>
        {body_html}
        {attachments}
        {authority}
        <p class="date">{structured["date"]}</p>
      </body>
    </html>
    """


def derive_preview_from_structured(structured: dict[str, Any]) -> str:
    normalized = normalize_structured(structured)
    parts = [normalized["title"]]
    if normalized.get("documentType"):
        parts.append(f"文种：{normalized['documentType']}")
    if normalized["documentNumber"]:
        parts.append(normalized["documentNumber"])
    parts.append(normalized["recipients"])
    parts.extend(item["text"] for item in normalized["body"])
    if normalized["attachments"]:
        parts.append(f"附件：{'；'.join(normalized['attachments'])}")
    parts.append(normalized["issuingAuthority"])
    parts.append(normalized["date"])
    return text_to_preview_html("\n".join(parts))


def render_pdf_bytes(structured: dict[str, Any], user_settings: dict[str, Any] | None = None) -> bytes:
    settings = merge_settings(user_settings)
    structured = normalize_structured(structured)

    page_width = settings["page_width"] * rl_mm
    page_height = settings["page_height"] * rl_mm
    left_margin = settings["left_margin"] * rl_mm
    right_margin = settings["right_margin"] * rl_mm
    top_margin = settings["top_margin"] * rl_mm
    bottom_margin = settings["bottom_margin"] * rl_mm
    content_width = page_width - left_margin - right_margin
    body_font_name = _resolve_pdf_font_name()

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(page_width, page_height))
    pdf.setTitle(structured["title"])
    pdf.setAuthor(structured.get("issuingAuthority") or "")

    title_font_size = float(settings["title_font_size"])
    body_font_size = float(settings["body_font_size"])
    line_height = float(settings["line_spacing"])
    paragraph_gap = body_font_size * 0.5
    first_line_indent = float(settings.get("paragraph_indent", 2)) * body_font_size
    current_y = page_height - top_margin

    def ensure_space(required_height: float, next_font_size: float):
        nonlocal current_y
        if current_y - required_height >= bottom_margin:
            return
        pdf.showPage()
        current_y = page_height - top_margin
        pdf.setFont(body_font_name, next_font_size)

    def draw_text_block(
        text: str,
        *,
        font_size: float,
        align: str = "left",
        indent: float = 0,
    ):
        nonlocal current_y
        max_width = content_width - (indent if align == "left" else 0)
        lines = _wrap_pdf_text(text, body_font_name, font_size, max_width)
        ensure_space(len(lines) * line_height + paragraph_gap, font_size)
        pdf.setFont(body_font_name, font_size)
        current_y = _draw_pdf_lines(
            pdf,
            lines,
            x_left=left_margin,
            x_right=page_width - right_margin,
            y_top=current_y,
            line_height=line_height,
            font_name=body_font_name,
            font_size=font_size,
            align=align,
            first_line_indent=indent,
        )
        current_y -= paragraph_gap

    if settings.get("format_mode") == "redhead":
        pdf.setFillColor(HexColor("#C52A2A"))
        draw_text_block(_header_mark(structured), font_size=min(title_font_size + 2, 26), align="center")
        pdf.setFillColor(HexColor("#222222"))
        if structured["documentNumber"]:
            draw_text_block(structured["documentNumber"], font_size=body_font_size, align="center")
        ensure_space(12, body_font_size)
        pdf.setStrokeColor(HexColor("#C52A2A"))
        pdf.setLineWidth(1.2)
        pdf.line(left_margin, current_y, page_width - right_margin, current_y)
        current_y -= line_height * 0.85
        pdf.setStrokeColor(HexColor("#222222"))
        draw_text_block(structured["title"], font_size=title_font_size, align="center")
    else:
        draw_text_block(structured["title"], font_size=title_font_size, align="center")
        if structured["documentNumber"]:
            draw_text_block(structured["documentNumber"], font_size=body_font_size, align="center")

    draw_text_block(structured["recipients"], font_size=body_font_size)

    for item in structured["body"]:
        level = item.get("level", "body")
        if level == "level1":
            draw_text_block(item.get("text", ""), font_size=body_font_size, indent=0)
        elif level == "level2":
            draw_text_block(item.get("text", ""), font_size=body_font_size, indent=0)
        else:
            draw_text_block(item.get("text", ""), font_size=body_font_size, indent=first_line_indent)

    if structured["attachments"]:
        draw_text_block(f"附件：{'；'.join(structured['attachments'])}", font_size=body_font_size)

    draw_text_block(structured["issuingAuthority"], font_size=body_font_size, align="right")
    draw_text_block(structured["date"], font_size=body_font_size, align="right")

    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


def _header_mark(structured: dict[str, Any]) -> str:
    authority = structured.get("issuingAuthority") or "发文机关"
    document_type = structured.get("documentType") or "通知"
    if document_type in {"公告", "通告", "公报", "纪要"}:
        return f"{authority}{document_type}"
    if document_type == "命令（令）":
        return f"{authority}命令"
    return f"{authority}文件"

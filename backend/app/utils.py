import json
import re
from datetime import datetime
from html import escape
from typing import Any


DEFAULT_TITLE = "关于有关工作的通知"
DEFAULT_RECIPIENTS = "各有关单位："
DEFAULT_AUTHORITY = "XX单位"
LEGAL_DOCUMENT_TYPES = [
    "决议",
    "决定",
    "命令（令）",
    "公报",
    "公告",
    "通告",
    "意见",
    "通知",
    "通报",
    "报告",
    "请示",
    "批复",
    "议案",
    "函",
    "纪要",
]


def sse_event(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def paragraph_level(text: str) -> str:
    if re.match(r"^[一二三四五六七八九十]+、", text):
        return "level1"
    if re.match(r"^（[一二三四五六七八九十]+）", text):
        return "level2"
    if re.match(r"^\d+\.", text):
        return "level3"
    if re.match(r"^（\d+）", text):
        return "level4"
    return "body"


def format_document_number(raw_value: str) -> str:
    raw_value = (raw_value or "").strip()
    if not raw_value:
        return ""
    normalized = raw_value.replace("［", "〔").replace("］", "〕").replace("[", "〔").replace("]", "〕")
    match = re.match(
        r"^([\u4e00-\u9fa5]{2,30}(?:公告|通知|通告|决定|请示|报告))\s*(?:[〔\[]?(\d{4})[〕\]]?|(\d{4})年)\s*第?(\d{1,4})号$",
        normalized,
    )
    if match:
        prefix, year_a, year_b, number = match.groups()
        year = year_a or year_b
        return f"{prefix}〔{year}〕{int(number)}号"
    return normalized


def extract_document_number(source_text: str, title: str = "") -> str:
    explicit_match = re.search(r"(发文字号|发布文号|文号)[:：]\s*([^\n]+)", source_text or "", re.MULTILINE)
    if explicit_match:
        return format_document_number(explicit_match.group(2))

    title_match = re.match(
        r"^([\u4e00-\u9fa5]{2,30}(?:公告|通知|通告|决定|请示|报告))\s*(?:[〔\[]?(\d{4})[〕\]]?|(\d{4})年)\s*第?(\d{1,4})号",
        (title or "").strip(),
    )
    if title_match:
        prefix, year_a, year_b, number = title_match.groups()
        year = year_a or year_b
        return format_document_number(f"{prefix}〔{year}〕{number}号")

    return ""


def split_title_and_document_number(title: str, document_number: str = "") -> tuple[str, str]:
    clean_title = (title or "").strip()
    clean_number = format_document_number(document_number)

    title_match = re.match(
        r"^([\u4e00-\u9fa5]{2,30}(?:公告|通知|通告|决定|请示|报告))\s*(?:[〔\[]?(\d{4})[〕\]]?|(\d{4})年)\s*第?(\d{1,4})号[\s：:]*",
        clean_title,
    )
    if title_match:
        prefix, year_a, year_b, number = title_match.groups()
        year = year_a or year_b
        inferred_number = format_document_number(f"{prefix}〔{year}〕{number}号")
        remainder = clean_title[title_match.end():].strip()
        clean_number = clean_number or inferred_number
        if remainder:
            clean_title = remainder

    if clean_number and clean_title.startswith(clean_number):
        clean_title = clean_title[len(clean_number):].strip(" ：:")

    return clean_title or DEFAULT_TITLE, clean_number


def extract_issuing_authority(source_text: str, title: str = "") -> str:
    if not source_text:
        return ""

    patterns = [
        r"(发布单位|发文单位|落款单位|署名单位)[:：]\s*([^\n]+)",
        r"(发文机关|机关名称)[:：]\s*([^\n]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, source_text)
        if match:
            return match.group(2).strip()

    if title:
        prefix_match = re.match(r"^([\u4e00-\u9fa5]{2,20})(公告|通知|通告|决定|请示|报告)", title.strip())
        if prefix_match:
            return prefix_match.group(1).strip()

    source_lines = [line.strip() for line in source_text.splitlines() if line.strip()]
    for line in source_lines:
        if re.fullmatch(r"[\u4e00-\u9fa5]{2,20}(部|厅|局|委|办|院|公司|集团|政府|法院|检察院)", line):
            return line

    return ""


def infer_document_type(title: str, explicit_type: str = "") -> str:
    if explicit_type and explicit_type in LEGAL_DOCUMENT_TYPES:
        return explicit_type

    clean_title = (title or "").strip()
    for doc_type in LEGAL_DOCUMENT_TYPES:
        normalized = doc_type.replace("（令）", "")
        if clean_title.endswith(doc_type) or clean_title.endswith(normalized):
            return doc_type

    return "通知"


def normalize_structured(data: dict[str, Any], source_text: str = "") -> dict[str, Any]:
    lines = [line.strip() for line in source_text.splitlines() if line.strip()]
    body = data.get("body", [])
    if not isinstance(body, list):
        body = []

    normalized_body = []
    for item in body:
        if isinstance(item, dict):
            text = str(item.get("text", "")).strip()
            if text:
                normalized_body.append(
                    {"level": item.get("level") or paragraph_level(text), "text": text}
                )
        elif isinstance(item, str) and item.strip():
            normalized_body.append({"level": paragraph_level(item.strip()), "text": item.strip()})

    suggestions = data.get("suggestions", [])
    if not isinstance(suggestions, list):
        suggestions = [str(suggestions)]

    attachments = data.get("attachments", [])
    if not isinstance(attachments, list):
        attachments = [str(attachments)]

    recipients = str(data.get("recipients") or "").strip()
    if recipients and not recipients.endswith(("：", ":")):
        recipients = f"{recipients}："

    title = str(data.get("title") or "").strip() or (lines[0] if lines else DEFAULT_TITLE)
    if not recipients:
        recipients = DEFAULT_RECIPIENTS

    if not normalized_body:
        body_lines = lines[2:] if len(lines) > 2 else [
            "为进一步规范公文处理工作，现将有关事项通知如下：",
            "一、提高思想认识。",
            "（一）压实工作责任。",
            "请认真贯彻执行。",
        ]
        normalized_body = [{"level": paragraph_level(line), "text": line} for line in body_lines]

    date_text = str(data.get("date") or "").strip() or datetime.now().strftime("%Y年%m月%d日")
    issuing_authority = str(
        data.get("issuingAuthority")
        or data.get("issuing_authority")
        or data.get("issuer")
        or ""
    ).strip()
    document_number = str(
        data.get("documentNumber")
        or data.get("document_number")
        or data.get("docNumber")
        or ""
    ).strip()
    document_type = str(
        data.get("documentType")
        or data.get("document_type")
        or data.get("docType")
        or ""
    ).strip()

    if not issuing_authority:
        issuing_authority = extract_issuing_authority(source_text, title)
    if not issuing_authority:
        issuing_authority = DEFAULT_AUTHORITY

    document_number = document_number or extract_document_number(source_text, title)
    title, document_number = split_title_and_document_number(title, document_number)
    document_type = infer_document_type(title, document_type)

    return {
        "title": title,
        "documentNumber": document_number,
        "documentType": document_type,
        "recipients": recipients,
        "body": normalized_body,
        "attachments": [str(item).strip() for item in attachments if str(item).strip()],
        "issuingAuthority": issuing_authority,
        "date": date_text,
        "suggestions": [str(item).strip() for item in suggestions if str(item).strip()],
    }


def text_to_preview_html(text: str) -> str:
    parts = [line.strip() for line in text.splitlines() if line.strip()]
    if not parts:
        return "<p>未解析到有效文本</p>"
    html_parts = []
    for index, line in enumerate(parts):
        safe_line = escape(line)
        if index == 0:
            html_parts.append(f"<h2>{safe_line}</h2>")
        else:
            html_parts.append(f"<p>{safe_line}</p>")
    return "".join(html_parts)


def loads_streamed_json(content: str) -> dict[str, Any]:
    raw = (content or "").strip()
    if not raw:
        raise json.JSONDecodeError("empty content", raw, 0)
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(raw[start : end + 1])
        raise


def plain_text_from_structured(structured: dict[str, Any]) -> str:
    normalized = normalize_structured(structured)
    parts = [normalized["title"]]
    if normalized["documentNumber"]:
        parts.append(normalized["documentNumber"])
    parts.append(normalized["recipients"])
    parts.extend(item.get("text", "") for item in normalized["body"])
    if normalized["attachments"]:
        parts.append(f"附件：{'；'.join(normalized['attachments'])}")
    parts.append(normalized["issuingAuthority"])
    parts.append(normalized["date"])
    return "\n".join(part for part in parts if part).strip()

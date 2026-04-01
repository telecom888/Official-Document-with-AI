import io
import logging
import os
import time

from flask import Flask, Response, jsonify, request, send_file

LOGGER = logging.getLogger(__name__)

from .services import (
    analyze_with_ai,
    build_openai_client,
    derive_preview_from_structured,
    document_to_html_and_text,
    generate_docx_bytes,
    generate_with_ai,
    iter_stream_text,
    render_pdf_bytes,
    resolve_ai_options,
    verify_ai_connection,
)
from .storage import has_saved_ai_config, load_ai_config, save_ai_config
from .utils import loads_streamed_json, normalize_structured, plain_text_from_structured, sse_event


def register_routes(app: Flask) -> None:
    @app.get("/api/health")
    def health_check():
        return jsonify(
            {
                "code": 200,
                "data": {
                    "status": "ok",
                    "aiConfigured": build_openai_client() is not None,
                    "model": resolve_ai_options()["model"],
                    "supportsClientConfig": True,
                    "configSaved": has_saved_ai_config(),
                },
            }
        )

    @app.post("/api/upload")
    def upload_document():
        file = request.files.get("file")
        if file is None:
            return jsonify({"code": 400, "message": "缺少文件"}), 400
        html, plain_text = document_to_html_and_text(io.BytesIO(file.read()))
        return jsonify({"code": 200, "data": {"html": html, "plainText": plain_text}})

    @app.get("/api/service/config")
    def get_service_config():
        config = load_ai_config()
        return jsonify(
            {
                "code": 200,
                "data": {
                    "aiConfig": config,
                    "saved": bool(config.get("apiKey")),
                },
            }
        )

    @app.post("/api/service/config")
    def save_service_config():
        payload = request.get_json(silent=True) or {}
        config = save_ai_config(payload.get("aiConfig") or payload)
        return jsonify(
            {
                "code": 200,
                "data": {
                    "aiConfig": config,
                    "saved": bool(config.get("apiKey")),
                },
            }
        )

    @app.post("/api/service/verify")
    def verify_service():
        payload = request.get_json(silent=True) or {}
        ai_config = payload.get("aiConfig")
        ok, message = verify_ai_connection(ai_config)
        status_code = 200 if ok else 400
        options = resolve_ai_options(ai_config)
        return (
            jsonify(
                {
                    "code": status_code,
                    "data": {
                        "ok": ok,
                        "message": message,
                        "received": {
                            "hasModel": bool(options["model"]),
                            "hasBaseUrl": bool(options["base_url"]),
                            "hasApiKey": bool(options["api_key"]),
                        },
                        "saved": has_saved_ai_config(),
                    },
                }
            ),
            status_code,
        )

    @app.post("/api/generate")
    def generate_document():
        payload = request.get_json(silent=True) or {}
        prompt = payload.get("prompt", "").strip()
        if not prompt:
            return jsonify({"code": 400, "message": "prompt 不能为空"}), 400
        ai_config = payload.get("aiConfig")
        document_options = payload.get("documentOptions")
        result = generate_with_ai(prompt, ai_config, document_options)
        source = "外部写稿服务" if build_openai_client(ai_config) is not None else "本地兜底处理"
        return jsonify(
            {
                "code": 200,
                "data": {
                    "plainText": plain_text_from_structured(result),
                    "structured": result,
                    "html": derive_preview_from_structured(result),
                    "processingSource": source,
                },
            }
        )

    @app.route("/api/generate/stream", methods=["GET", "POST"])
    def generate_document_stream():
        payload = request.get_json(silent=True) or {}
        prompt = (
            payload.get("prompt", "").strip()
            if request.method == "POST"
            else request.args.get("prompt", "").strip()
        )
        ai_config = payload.get("aiConfig") if request.method == "POST" else _get_ai_options_from_query()
        document_options = payload.get("documentOptions") if request.method == "POST" else {}
        if not prompt:
            return jsonify({"code": 400, "message": "prompt 不能为空"}), 400

        def generate():
            yield sse_event("start", {"message": "开始拟制文稿"})
            yield sse_event("partial", {"promptSummary": _summarize_prompt(prompt)})
            using_external = build_openai_client(ai_config) is not None
            yield sse_event("partial", {"processingSource": _processing_source(using_external)})
            if not using_external:
                yield sse_event(
                    "partial",
                    {
                        "modelPreview": "当前未配置外部写稿服务参数，已转为本地兜底拟稿。",
                        "processingSource": "本地兜底处理",
                    },
                )

            for step, progress in [
                ("分析来文意图", 15),
                ("规划文稿结构", 35),
                ("形成正文内容", 55),
                ("整理日期与附件", 80),
            ]:
                time.sleep(0.15)
                yield sse_event("progress", {"step": step, "progress": progress})

            try:
                if using_external:
                    assembled = ""
                    for delta in iter_stream_text(
                        [
                            {
                                "role": "system",
                                "content": (
                                    "你是一名党政机关公文写作与格式整理助手。"
                                    "请返回结构化 JSON，字段包含 title, documentNumber, documentType, recipients, body, attachments, issuingAuthority, date, suggestions。"
                                    + _document_directive(document_options)
                                    + "只返回 JSON。"
                                ),
                            },
                            {"role": "user", "content": prompt},
                        ],
                        ai_config,
                    ):
                        assembled += delta
                        if len(assembled) % 60 < len(delta):
                            yield sse_event(
                                "partial",
                                {
                                    "modelPreview": assembled[-240:],
                                    "processingSource": "外部写稿服务",
                                },
                            )
                    try:
                        result = normalize_structured(loads_streamed_json(assembled), prompt)
                    except Exception:
                        yield sse_event("progress", {"step": "校正生成结果", "progress": 88})
                        yield sse_event("partial", {"modelPreview": "外部返回内容已生成，正在按公文要素重新整理。"})
                        result = generate_with_ai(prompt, ai_config, document_options)
                else:
                    result = generate_with_ai(prompt, ai_config, document_options)
                yield from _emit_post_process_events(result, _processing_source(using_external))
            except Exception as exc:
                yield sse_event("error", {"message": str(exc)})

        return Response(generate(), headers=_sse_headers(), mimetype="text/event-stream")

    @app.route("/api/ai/layout/stream", methods=["GET", "POST"])
    def ai_layout_stream():
        payload = request.get_json(silent=True) or {}
        text = (
            payload.get("text", "").strip()
            if request.method == "POST"
            else request.args.get("text", "").strip()
        )
        ai_config = payload.get("aiConfig") if request.method == "POST" else _get_ai_options_from_query()
        document_options = payload.get("documentOptions") if request.method == "POST" else {}
        if not text:
            return jsonify({"code": 400, "message": "text 不能为空"}), 400

        def generate():
            yield sse_event("start", {"message": "开始格式整理"})
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            partial_title = lines[0] if lines else "关于有关工作的通知"
            using_external = build_openai_client(ai_config) is not None
            yield sse_event("partial", {"processingSource": _processing_source(using_external)})
            if not using_external:
                yield sse_event(
                    "partial",
                    {
                        "modelPreview": "当前未配置外部写稿服务参数，已转为本地规则整理。",
                        "processingSource": "本地兜底处理",
                    },
                )

            for step, progress in [
                ("解析文稿内容", 15),
                ("识别公文要素", 40),
                ("整理层级结构", 65),
                ("形成处理建议", 85),
            ]:
                time.sleep(0.15)
                yield sse_event("progress", {"step": step, "progress": progress})
                if progress == 40:
                    yield sse_event("partial", {"title": partial_title})

            try:
                if using_external:
                    assembled = ""
                    for delta in iter_stream_text(
                        [
                            {
                                "role": "system",
                                "content": (
                                    "你是一名党政机关公文格式整理助手。"
                                    "请返回结构化 JSON，字段包含 title, documentNumber, documentType, recipients, body, attachments, issuingAuthority, date, suggestions。"
                                    + _document_directive(document_options)
                                    + "只返回 JSON。"
                                ),
                            },
                            {"role": "user", "content": text},
                        ],
                        ai_config,
                    ):
                        assembled += delta
                        if len(assembled) % 60 < len(delta):
                            yield sse_event(
                                "partial",
                                {
                                    "modelPreview": assembled[-240:],
                                    "processingSource": "外部写稿服务",
                                },
                            )
                    try:
                        result = normalize_structured(loads_streamed_json(assembled), text)
                    except Exception:
                        yield sse_event("progress", {"step": "校正识别结果", "progress": 88})
                        yield sse_event("partial", {"modelPreview": "外部返回内容已生成，正在按公文要素重新整理。"})
                        result = analyze_with_ai(text, ai_config, document_options)
                else:
                    result = analyze_with_ai(text, ai_config, document_options)
                yield from _emit_post_process_events(result, _processing_source(using_external))
            except Exception as exc:
                yield sse_event("error", {"message": str(exc)})

        return Response(generate(), headers=_sse_headers(), mimetype="text/event-stream")

    @app.route("/api/compose/stream", methods=["POST"])
    def compose_document_stream():
        payload = request.get_json(silent=True) or {}
        prompt = payload.get("prompt", "").strip()
        ai_config = payload.get("aiConfig")
        document_options = payload.get("documentOptions")
        if not prompt:
            return jsonify({"code": 400, "message": "prompt 不能为空"}), 400

        def generate():
            yield sse_event("start", {"message": "开始一键成稿"})
            yield sse_event("partial", {"promptSummary": _summarize_prompt(prompt)})
            using_external = build_openai_client(ai_config) is not None
            yield sse_event("partial", {"processingSource": _processing_source(using_external)})
            if not using_external:
                yield sse_event(
                    "partial",
                    {
                        "modelPreview": "当前未配置外部写稿服务参数，已转为本地兜底拟稿。",
                        "processingSource": "本地兜底处理",
                    },
                )

            for step, progress in [
                ("理解办文意图", 12),
                ("起草正式文稿", 35),
                ("梳理层级表述", 60),
                ("形成结构结果", 85),
            ]:
                time.sleep(0.15)
                yield sse_event("progress", {"step": step, "progress": progress})

            try:
                if using_external:
                    assembled = ""
                    for delta in iter_stream_text(
                        [
                            {
                                "role": "system",
                                "content": (
                                    "你是一名党政机关公文写作与格式整理助手。"
                                    "如果用户给出了标题、发文字号、发布日期、发布单位、正文层级，必须优先保留。"
                                    "请返回结构化 JSON，字段包含 title, documentNumber, documentType, recipients, body, attachments, issuingAuthority, date, suggestions。"
                                    + _document_directive(document_options)
                                    + "body 为数组，每项包含 level 和 text。只返回 JSON。"
                                ),
                            },
                            {"role": "user", "content": prompt},
                        ],
                        ai_config,
                    ):
                        assembled += delta
                        if len(assembled) % 60 < len(delta):
                            yield sse_event(
                                "partial",
                                {
                                    "modelPreview": assembled[-240:],
                                    "processingSource": "外部写稿服务",
                                },
                            )
                    yield sse_event("progress", {"step": "解析结构化结果", "progress": 90})
                    try:
                        result = normalize_structured(loads_streamed_json(assembled), prompt)
                    except Exception:
                        yield sse_event("progress", {"step": "校正生成结果", "progress": 92})
                        yield sse_event("partial", {"modelPreview": "外部返回内容已生成，正在按公文要素重新整理。"})
                        result = generate_with_ai(prompt, ai_config, document_options)
                else:
                    result = generate_with_ai(prompt, ai_config, document_options)
                yield from _emit_post_process_events(result, _processing_source(using_external))
            except Exception as exc:
                yield sse_event("error", {"message": str(exc)})

        return Response(generate(), headers=_sse_headers(), mimetype="text/event-stream")

    @app.post("/api/export/docx")
    def export_docx():
        payload = request.get_json(silent=True) or {}
        buffer = generate_docx_bytes(payload.get("structured") or {}, payload.get("settings") or {})
        return send_file(
            buffer,
            as_attachment=True,
            download_name="gov-document.docx",
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    @app.post("/api/export/pdf")
    def export_pdf():
        payload = request.get_json(silent=True) or {}
        pdf = render_pdf_bytes(payload.get("structured") or {}, payload.get("settings") or {})
        return send_file(
            io.BytesIO(pdf),
            as_attachment=True,
            download_name="gov-document.pdf",
            mimetype="application/pdf",
        )

    @app.post("/api/export_to_path")
    def export_to_path():
        payload = request.get_json(silent=True) or {}
        save_path = payload.get("path")
        file_type = payload.get("type")
        structured = payload.get("structured") or {}
        settings = payload.get("settings") or {}

        if not save_path:
            return jsonify({"code": 400, "message": "保存路径不能为空"}), 400
        if not file_type:
            return jsonify({"code": 400, "message": "文件类型不能为空"}), 400

        try:
            if file_type == "docx":
                buffer = generate_docx_bytes(structured, settings)
                with open(save_path, "wb") as f:
                    f.write(buffer.getvalue())
            elif file_type == "pdf":
                pdf = render_pdf_bytes(structured, settings)
                with open(save_path, "wb") as f:
                    f.write(pdf)
            else:
                return jsonify({"code": 400, "message": f"不支持的文件类型: {file_type}"}), 400

            return jsonify({"code": 200, "message": "Success"})
        except Exception as e:
            LOGGER.error("export_to_path error: %s", e, exc_info=True)
            return jsonify({"code": 500, "message": f"导出失败: {str(e)}"}), 500

    @app.get("/api/download_temp/<filename>")
    def download_temp_file(filename):
        import tempfile

        temp_dir = tempfile.gettempdir()
        safe_filename = os.path.basename(filename)
        if not safe_filename:
            return jsonify({"code": 400, "message": "无效的文件名"}), 400

        filepath = os.path.join(temp_dir, safe_filename)
        if not os.path.exists(filepath):
            return jsonify({"code": 404, "message": "文件不存在或已过期"}), 404

        try:
            return send_file(
                filepath,
                as_attachment=True,
                download_name=safe_filename,
                mimetype="application/octet-stream",
            )
        except Exception as e:
            LOGGER.error("download_temp_file error: %s", e, exc_info=True)
            return jsonify({"code": 500, "message": f"下载失败: {str(e)}"}), 500


def _emit_post_process_events(result: dict, processing_source: str):
    yield sse_event("progress", {"step": "整理成文要素", "progress": 95})
    yield sse_event(
        "partial",
        {
            "title": result.get("title", ""),
            "modelPreview": "已完成文稿拟制，正在整理发文字号、落款和版式预览。\n\n"
            + plain_text_from_structured(result)[:280],
            "processingSource": processing_source,
        },
    )
    yield sse_event("progress", {"step": "生成版式预览", "progress": 98})
    yield sse_event("progress", {"step": "处理完成", "progress": 100})
    yield sse_event("complete", {**result, "processingSource": processing_source})


def _sse_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }


def _get_ai_options_from_query() -> dict[str, str]:
    return {
        "apiKey": request.args.get("apiKey", "").strip(),
        "model": request.args.get("model", "").strip(),
        "baseUrl": request.args.get("baseUrl", "").strip(),
    }


def _processing_source(using_external: bool) -> str:
    return "外部写稿服务" if using_external else "本地兜底处理"


def _summarize_prompt(prompt: str) -> str:
    return prompt[:40] + ("..." if len(prompt) > 40 else "")


def _document_directive(document_options: dict | None) -> str:
    options = document_options or {}
    format_mode = options.get("formatMode") or "official"
    document_type = options.get("documentType") or "auto"
    type_text = (
        f"用户指定文种为“{document_type}”，必须严格使用该法定文种。"
        if document_type != "auto"
        else "请在15种法定公文文种中判断最合适文种。"
    )
    format_text = (
        "当前为红头文件模式，应体现版头、红色分隔线、发文字号等规范结构。"
        if format_mode == "redhead"
        else "当前为普通公文模式，应保持法定公文规范和庄重版式。"
    )
    return type_text + format_text

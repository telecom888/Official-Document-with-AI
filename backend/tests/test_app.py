import io
import os
import sys
import unittest
import zipfile
from unittest.mock import patch

from docx import Document

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.services import generate_docx_bytes, render_pdf_bytes, verify_ai_connection


class AppTestCase(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["code"], 200)

    def test_generate(self):
        response = self.client.post(
            "/api/generate",
            json={
                "prompt": "\u64b0\u5199\u5173\u4e8e\u5e74\u5ea6\u603b\u7ed3\u4f1a\u8bae\u7684\u901a\u77e5\uff0c\u4e3b\u9001\u673a\u5173\u4e3a\u5404\u5904\u5ba4\u3002",
                "aiConfig": {"model": "deepseek-chat", "baseUrl": "https://api.deepseek.com", "apiKey": ""},
                "documentOptions": {"formatMode": "official", "documentType": "\u901a\u77e5"},
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("structured", response.json["data"])
        self.assertIn("issuingAuthority", response.json["data"]["structured"])
        self.assertEqual(response.json["data"]["structured"]["documentType"], "\u901a\u77e5")

    def test_extract_issuing_authority_and_document_number_from_title(self):
        response = self.client.post(
            "/api/generate",
            json={
                "prompt": (
                    "\u6807\u9898\uff1a\u5546\u52a1\u90e8\u516c\u544a2026\u5e74\u7b2c13\u53f7 \u516c\u5e03\u8c03\u6574\u5bf9\u52a0\u62ff\u5927\u53cd\u6b67\u89c6\u63aa\u65bd\n"
                    "\u53d1\u6587\u65e5\u671f\uff1a2026\u5e743\u67087\u65e5\n"
                    "\u6b63\u6587\u5185\u5bb9\u8981\u70b9\n"
                    "\u4e00\u3001\u53cd\u6b67\u89c6\u8c03\u67e5\u60c5\u51b5"
                ),
                "aiConfig": {"model": "deepseek-chat", "baseUrl": "https://api.deepseek.com", "apiKey": ""},
                "documentOptions": {"formatMode": "redhead", "documentType": "\u516c\u544a"},
            },
        )
        self.assertEqual(response.status_code, 200)
        structured = response.json["data"]["structured"]
        self.assertEqual(structured["issuingAuthority"], "\u5546\u52a1\u90e8")
        self.assertEqual(structured["documentNumber"], "\u5546\u52a1\u90e8\u516c\u544a\u30142026\u3015\u0031\u0033\u53f7")
        self.assertEqual(structured["title"], "\u516c\u5e03\u8c03\u6574\u5bf9\u52a0\u62ff\u5927\u53cd\u6b67\u89c6\u63aa\u65bd")

    def test_upload(self):
        doc = Document()
        doc.add_paragraph("\u5173\u4e8e\u53ec\u5f00\u4f1a\u8bae\u7684\u901a\u77e5")
        doc.add_paragraph("\u5404\u5904\u5ba4\uff1a")
        doc.add_paragraph("\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\u3002")
        stream = io.BytesIO()
        doc.save(stream)
        stream.seek(0)
        response = self.client.post(
            "/api/upload",
            data={"file": (stream, "sample.docx")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("plainText", response.json["data"])

    def test_docx_export_keeps_first_line_indent(self):
        buffer = generate_docx_bytes(
            {
                "title": "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5",
                "documentNumber": "\u5546\u8d38\u52a0\u51fd\u30142026\u30147\u53f7",
                "documentType": "\u51fd",
                "recipients": "\u5404\u6709\u5173\u5355\u4f4d\uff1a",
                "body": [
                    {"level": "body", "text": "\u4e3a\u8fdb\u4e00\u6b65\u505a\u597d\u76f8\u5173\u5de5\u4f5c\uff0c\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\uff1a"},
                    {"level": "level1", "text": "\u4e00\u3001\u63d0\u9ad8\u601d\u60f3\u8ba4\u8bc6\u3002"},
                    {"level": "body", "text": "\u8bf7\u5404\u5355\u4f4d\u7ed3\u5408\u5b9e\u9645\u8ba4\u771f\u6293\u597d\u843d\u5b9e\u3002"},
                ],
                "attachments": [],
                "issuingAuthority": "\u5546\u8d38\u5c40",
                "date": "2026\u5e743\u67086\u65e5",
            },
            {"paragraph_indent": 2},
        )
        with zipfile.ZipFile(buffer) as archive:
            document_xml = archive.read("word/document.xml").decode("utf-8")
            styles_xml = archive.read("word/styles.xml").decode("utf-8")
        self.assertIn('w:pStyle w:val="GovBody"', document_xml)
        self.assertIn('w:firstLineChars="200"', styles_xml)

    def test_redhead_docx_export_keeps_red_separator(self):
        buffer = generate_docx_bytes(
            {
                "title": "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5",
                "documentNumber": "\u5546\u8d38\u52a0\u51fd\u30142026\u30147\u53f7",
                "documentType": "\u51fd",
                "recipients": "\u5404\u6709\u5173\u5355\u4f4d\uff1a",
                "body": [{"level": "body", "text": "\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\uff1a"}],
                "attachments": [],
                "issuingAuthority": "\u5546\u8d38\u5c40",
                "date": "2026\u5e743\u67086\u65e5",
            },
            {"format_mode": "redhead"},
        )
        with zipfile.ZipFile(buffer) as archive:
            document_xml = archive.read("word/document.xml").decode("utf-8")
        self.assertIn('w:bottom', document_xml)
        self.assertIn('w:color="C52A2A"', document_xml)

    def test_redhead_docx_export_orders_header_number_title(self):
        buffer = generate_docx_bytes(
            {
                "title": "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5",
                "documentNumber": "ACME\u30142026\u30157\u53f7",
                "documentType": "\u901a\u77e5",
                "recipients": "\u5404\u6709\u5173\u5355\u4f4d\uff1a",
                "body": [{"level": "body", "text": "\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\uff1a"}],
                "attachments": [],
                "issuingAuthority": "ACME",
                "date": "2026\u5e743\u67086\u65e5",
            },
            {"format_mode": "redhead"},
        )
        doc = Document(buffer)
        paragraphs = [paragraph.text.strip() for paragraph in doc.paragraphs if paragraph.text.strip()]
        self.assertGreaterEqual(len(paragraphs), 4)
        self.assertEqual(paragraphs[0], "ACME\u6587\u4ef6")
        self.assertEqual(paragraphs[1], "ACME\u30142026\u30157\u53f7")
        self.assertEqual(paragraphs[2], "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5")

    def test_official_docx_export_orders_title_before_number(self):
        buffer = generate_docx_bytes(
            {
                "title": "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5",
                "documentNumber": "ACME\u30142026\u30157\u53f7",
                "documentType": "\u901a\u77e5",
                "recipients": "\u5404\u6709\u5173\u5355\u4f4d\uff1a",
                "body": [{"level": "body", "text": "\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\uff1a"}],
                "attachments": [],
                "issuingAuthority": "ACME",
                "date": "2026\u5e743\u67086\u65e5",
            },
            {"format_mode": "official"},
        )
        doc = Document(buffer)
        paragraphs = [paragraph.text.strip() for paragraph in doc.paragraphs if paragraph.text.strip()]
        self.assertGreaterEqual(len(paragraphs), 3)
        self.assertEqual(paragraphs[0], "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5")
        self.assertEqual(paragraphs[1], "ACME\u30142026\u30157\u53f7")

    def test_pdf_export_returns_pdf_bytes(self):
        pdf = render_pdf_bytes(
            {
                "title": "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5",
                "documentNumber": "ACME\u30142026\u30157\u53f7",
                "documentType": "\u901a\u77e5",
                "recipients": "\u5404\u6709\u5173\u5355\u4f4d\uff1a",
                "body": [{"level": "body", "text": "\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\uff1a"}],
                "attachments": [],
                "issuingAuthority": "ACME",
                "date": "2026\u5e743\u67086\u65e5",
            },
            {"format_mode": "redhead"},
        )
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_pdf_export_endpoint(self):
        response = self.client.post(
            "/api/export/pdf",
            json={
                "structured": {
                    "title": "\u5173\u4e8e\u505a\u597d\u6709\u5173\u5de5\u4f5c\u7684\u901a\u77e5",
                    "documentNumber": "ACME\u30142026\u30157\u53f7",
                    "documentType": "\u901a\u77e5",
                    "recipients": "\u5404\u6709\u5173\u5355\u4f4d\uff1a",
                    "body": [{"level": "body", "text": "\u73b0\u5c06\u6709\u5173\u4e8b\u9879\u901a\u77e5\u5982\u4e0b\uff1a"}],
                    "attachments": [],
                    "issuingAuthority": "ACME",
                    "date": "2026\u5e743\u67086\u65e5",
                },
                "settings": {"format_mode": "official"},
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(b"%PDF"))

    @patch("app.services.OpenAI")
    def test_verify_accepts_resolved_option_keys(self, openai_mock):
        openai_instance = openai_mock.return_value
        openai_instance.chat.completions.create.return_value.choices = [
            type("Choice", (), {"message": type("Message", (), {"content": "\u8fde\u63a5\u6210\u529f"})()})()
        ]
        ok, message = verify_ai_connection(
            {"api_key": "test-key", "base_url": "https://example.com", "model": "demo-model"}
        )
        self.assertTrue(ok)
        self.assertEqual(message, "\u8fde\u63a5\u6210\u529f")


if __name__ == "__main__":
    unittest.main()

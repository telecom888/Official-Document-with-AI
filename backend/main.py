import base64
import logging
import os
import subprocess
import sys
import threading
import time

import requests
import webview

from app.runtime import get_log_file_path, setup_logging, show_error_dialog

LOGGER = logging.getLogger(__name__)
setup_logging()


class WebviewApi:
    def __init__(self):
        self.window = None

    def set_window(self, window):
        self.window = window

    def _default_save_dir(self):
        home = os.path.expanduser("~")
        preferred_dirs = [
            os.path.join(home, "Documents"),
            os.path.join(home, "Downloads"),
            home,
        ]
        for path in preferred_dirs:
            if path and os.path.isdir(path):
                return path
        return home or os.getcwd()

    @staticmethod
    def _normalize_dialog_result(result):
        if isinstance(result, (list, tuple)):
            return result[0] if result else None
        return result

    def _tkinter_save_dialog(self, filename, file_types_desc):
        try:
            import tkinter as tk
            from tkinter import filedialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)

            ext = os.path.splitext(filename)[1]
            save_path = filedialog.asksaveasfilename(
                defaultextension=ext,
                filetypes=[(file_types_desc, f"*{ext}"), ("All files", "*.*")],
                initialfile=filename,
                initialdir=self._default_save_dir(),
            )
            root.destroy()
            return save_path if save_path else None
        except Exception as e:
            LOGGER.error("tkinter save dialog error: %s", e, exc_info=True)
            return None

    def save_file_dialog(self, file_type):
        import datetime

        try:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            if file_type == "pdf":
                filename = f"gov-document-{timestamp}.pdf"
                file_types = ("PDF files (*.pdf)",)
                file_types_desc = "PDF files"
            else:
                filename = f"gov-document-{timestamp}.docx"
                file_types = ("Word files (*.docx)",)
                file_types_desc = "Word files"

            default_dir = self._default_save_dir()
            save_path = None

            if self.window is not None:
                try:
                    save_path = self.window.create_file_dialog(
                        webview.SAVE_DIALOG,
                        directory=default_dir,
                        save_filename=filename,
                        file_types=file_types,
                    )
                    LOGGER.info("Dialog returned: %s (type: %s)", save_path, type(save_path).__name__)
                except TypeError:
                    save_path = self.window.create_file_dialog(
                        webview.SAVE_DIALOG,
                        directory=default_dir,
                        save_filename=filename,
                    )
                    LOGGER.info("Dialog (fallback) returned: %s", save_path)
                except Exception as dialog_error:
                    LOGGER.warning("Native save dialog unavailable: %s", dialog_error, exc_info=True)

            save_path = self._normalize_dialog_result(save_path)
            if save_path:
                LOGGER.info("Save dialog selected path: %s", save_path)
                return save_path

            LOGGER.info("pywebview dialog failed, trying tkinter fallback")
            return self._tkinter_save_dialog(filename, file_types_desc)
        except Exception as e:
            LOGGER.error("save_file_dialog error: %s", e, exc_info=True)
            return None

    def save_file_with_dialog(self, file_type, content_base64):
        import datetime

        try:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            if file_type == "pdf":
                filename = f"gov-document-{timestamp}.pdf"
                file_types_desc = "PDF files"
            else:
                filename = f"gov-document-{timestamp}.docx"
                file_types_desc = "Word files"

            save_path = self._tkinter_save_dialog(filename, file_types_desc)
            if not save_path:
                return {"success": False, "error": "用户取消了保存"}

            file_content = base64.b64decode(content_base64)
            with open(save_path, "wb") as f:
                f.write(file_content)

            LOGGER.info("File saved to: %s", save_path)
            return {"success": True, "path": save_path}
        except Exception as e:
            LOGGER.error("save_file_with_dialog error: %s", e, exc_info=True)
            return {"success": False, "error": str(e)}

    def export_via_browser(self, file_type, content_base64):
        import datetime
        import tempfile
        import webbrowser

        try:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            if file_type == "pdf":
                filename = f"gov-document-{timestamp}.pdf"
            else:
                filename = f"gov-document-{timestamp}.docx"

            temp_dir = tempfile.gettempdir()
            temp_path = os.path.join(temp_dir, filename)

            file_content = base64.b64decode(content_base64)
            with open(temp_path, "wb") as f:
                f.write(file_content)

            download_url = f"http://127.0.0.1:5000/api/download_temp/{filename}"
            LOGGER.info("Opening browser for download: %s", download_url)

            webbrowser.open(download_url)
            return {"success": True, "message": "已在浏览器中打开下载链接"}
        except Exception as e:
            LOGGER.error("export_via_browser error: %s", e, exc_info=True)
            return {"success": False, "error": str(e)}


def get_frontend_dir():
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, "frontend", "dist")

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_root, "frontend", "dist")


def wait_for_backend(host="127.0.0.1", port=5000, timeout=30):
    url = f"http://{host}:{port}/api/health"
    start_time = time.time()

    while time.time() - start_time < timeout:
        try:
            response = requests.get(url, timeout=1)
            if response.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.5)

    return False


def start_backend():
    try:
        if hasattr(sys, "_MEIPASS"):
            sys.path.insert(0, sys._MEIPASS)

        from app import create_app

        frontend_dir = get_frontend_dir()
        app = create_app(frontend_dir)
        app.run(host="127.0.0.1", port=5000, debug=False, threaded=True, use_reloader=False)
    except Exception as e:
        LOGGER.exception("Backend error: %s", e)


def on_closing():
    try:
        requests.post("http://127.0.0.1:5000/shutdown", timeout=2)
    except Exception:
        pass


def main():
    LOGGER.info("Starting GovPage")
    backend_thread = threading.Thread(target=start_backend, daemon=True)
    backend_thread.start()

    if not wait_for_backend():
        log_path = get_log_file_path()
        message = f"后端服务启动失败，请查看日志：\n{log_path}"
        LOGGER.error(message)
        show_error_dialog(message)
        sys.exit(1)

    LOGGER.info("Backend ready, launching webview window")

    webview.settings['ALLOW_DOWNLOADS'] = True

    api = WebviewApi()

    window = webview.create_window(
        "党政机关公文智能处理系统",
        "http://127.0.0.1:5000",
        width=1400,
        height=900,
        min_size=(1000, 700),
        text_select=True,
        js_api=api,
    )

    api.set_window(window)

    window.events.closing += on_closing

    webview.start(debug=False)


if __name__ == "__main__":
    main()

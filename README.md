# 党政机关公文智能处理系统

这是一个可运行的前后端分离项目，包含：

- `frontend/`：Vue 3 + Vite + Element Plus 前端
- `backend/`：Flask + python-docx + ReportLab 后端
- AI 流式生成与排版：`/api/generate/stream`、`/api/ai/layout/stream`
- 国标默认参数 + 自定义参数面板 + DOCX/PDF 导出

## 目录结构

```text
backend/
  app/
    __init__.py
    config.py
    routes.py
    services.py
    utils.py
  tests/
    test_app.py
  app.py

frontend/
  src/
    components/
      layout/
      panels/
    composables/
      useDocumentWorkflow.js
    App.vue
    main.js
    styles.css
```

## 运行方式

### 后端

```powershell
cd D:\govpage\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

可选环境变量：

- `DEEPSEEK_API_KEY` 或 `OPENAI_API_KEY`
- `AI_BASE_URL`，默认 `https://api.deepseek.com`
- `AI_MODEL`，默认 `deepseek-chat`

现在支持由前端用户直接填写 `API Key / Model / Base URL` 覆盖后端默认配置。
未配置前端或后端 API Key 时，后端会使用本地规则生成兜底结构化结果，但仍会保留流式进度，避免长时间无反馈。

### 前端

```powershell
cd D:\govpage\frontend
npm install
npm run dev
```

开发环境默认将 `/api` 代理到 `http://127.0.0.1:5000`。
前端端口不再写死，启动时可自定义：

```powershell
npm run dev -- --port 3000
```

### 测试与验证

```powershell
python -m unittest discover -s backend\tests
cd D:\govpage\frontend
npm run build
```

## 已实现接口

- `POST /api/upload`
- `POST /api/generate`
- `GET /api/generate/stream`
- `GET /api/ai/layout/stream`
- `GET /api/health`
- `POST /api/export/docx`
- `POST /api/export/pdf`

## 当前实现说明

- 已优先实现 AI 流式输出，前端可看到开始、阶段进度、部分结果、完成态。
- 公文描述生成与公文结构识别都支持 SSE，避免用户长时间无反馈。
- 后端增加了结构化结果归一化和 HTML 转义，降低异常数据和预览注入风险。
- 前端已经组件化拆分，便于继续扩展编辑器、模板中心、历史版本等模块。
- PDF 导出改为基于 ReportLab 直接生成，优先加载系统中文 TTF 字体；如需指定字体，可设置环境变量 `GOVPAGE_PDF_FONT` 指向字体文件路径。
- 当前尚未实现 OCR、数据库持久化、用户认证、历史版本和批量任务。

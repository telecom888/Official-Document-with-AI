# PyInstaller + pywebview 打包说明

## 环境要求

- Python 3.8+
- Node.js 18+ (仅用于构建前端)

## 快速打包

双击运行 `build.bat` 或在项目根目录执行：

```powershell
.\build.bat
```

## 手动打包步骤

### 1. 构建前端

```powershell
cd frontend
npm install
npm run build
cd ..
```

### 2. 安装 Python 依赖

```powershell
cd backend
pip install -r requirements.txt
cd ..
```

### 3. 执行打包

```powershell
pyinstaller govpage.spec --clean --noconfirm
```

## 输出文件

打包完成后，输出文件位于 `dist/` 目录：

- `dist/党政机关公文智能处理系统.exe` - 单文件可执行程序

## 图标设置

应用图标位于 `assets/icon.ico`。如需更换：

1. 准备 256x256 或更大的 PNG 格式图标
2. 放置到 `assets/icon.png`
3. 重新执行打包（会自动转换为 ICO）

## 开发模式

### 启动后端

```powershell
cd backend
python app.py
```

### 启动前端开发服务器

```powershell
cd frontend
npm run dev
```

### 使用 pywebview 调试

```powershell
cd backend
python main.py
```

## 打包体积

使用 PyInstaller + pywebview 打包的体积比 Electron 小很多：

- Windows: 约 80-120 MB (单文件)
- 首次启动可能需要几秒钟解压

## 常见问题

### Q: 打包后运行报错找不到模块

检查 `govpage.spec` 文件中的 `hiddenimports` 列表，添加缺失的模块。

### Q: 前端页面空白

确保 `frontend/dist` 目录存在且包含 `index.html`：

```powershell
cd frontend
npm run build
```

### Q: 图标不显示

确保图标文件路径正确，且为有效的 ICO 格式。

### Q: 运行时提示缺少 DLL

安装 Visual C++ Redistributable：
- 下载地址: https://aka.ms/vs/17/release/vc_redist.x64.exe

## 文件结构

```
govpage/
├── backend/
│   ├── app/              # Flask 后端代码
│   ├── main.py           # pywebview 入口
│   └── requirements.txt  # Python 依赖
├── frontend/
│   ├── src/              # Vue 前端源码
│   └── dist/             # 构建输出 (打包时包含)
├── assets/               # 图标资源
├── govpage.spec          # PyInstaller 配置
└── build.bat             # 一键打包脚本
```

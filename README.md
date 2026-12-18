# 设备采购助手

逐轮收集设备、用途、规格、数量、预算和特殊要求，生成低、中、高三档采购方案。支持导出 Word、Markdown 和打印版。

## 本地运行

安装 Python 3 后，在项目目录运行 `python server.py`。Windows 也可以双击 `启动采购助手.bat`。在浏览器打开 [设备采购助手](http://localhost:8765/)。

使用 AI 生成方案时，在运行环境设置 `DEEPSEEK_API_KEY`，或在项目根目录创建仅供本地使用的 `config.json` 并填写 `api_key`。未配置密钥时，系统可以收集需求并整理询价单。

## 部署

### 在 GitHub 上打开

在本仓库点击 **Code → Codespaces → Create codespace on main**。环境启动后，应用会自动运行。若浏览器未自动打开，在 Codespaces 的 **Ports** 面板打开 **设备采购助手（8765）**。

未提供密钥时可体验需求收集和询价单。如需 AI 方案，请在 [GitHub Codespaces Secrets](https://github.com/settings/codespaces) 中添加 `DEEPSEEK_API_KEY`，授权给本仓库，然后重启 Codespace。活动的 Codespace 会占用账号配额。

### 在自己的服务器运行

Python 服务监听 `127.0.0.1:8765`。在服务器运行 `python server.py`，由 Nginx 等反向代理同时对外提供网页和 `/api/chat` 接口。密钥放在服务器环境变量或本地配置中。

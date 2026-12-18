# 设备采购助手

设备采购助手是一款面向高校教师和行政人员的网页应用。它把「想给一间教室配设备」这样的初步想法，整理成一份**可以比较、询价和验收的采购清单**。项目适用于会议室、办公、教学等设备采购场景。

使用时，老师先描述要买什么、用来做什么。助手把已知的用途、规格、数量和预算填入需求表，每轮只追问一个缺失的信息。最后确认是否有其他特殊需求，例如复用现有设备、不能打孔或需要三年上门售后。收齐后，系统根据这些条件生成低、中、高三档方案，列出推荐配置、数量、参考单价、合计和验收要点，供老师比较并向供应商询价。

## 功能说明

| 功能 | 实际用途 |
| --- | --- |
| 对话收集需求 | 支持自由输入和快捷选项。一次说清多项信息时，自动跳过已经确认的问题。 |
| 查看和修改需求 | 侧栏显示采集进度，可直接修改预算、数量等字段。对话保存在当前浏览器。 |
| 确认特殊要求 | 在生成前最后确认特殊需求。方案会说明如何落实兼容、安装、售后等条件，并校验部分明确的安装与连接冲突。 |
| 比较三档方案 | 展示经济实用型、标准主流型和高端专业型。根据数量和参考单价汇总金额，并在可判断时提示超预算。 |
| 保存和导出 | 支持 Word、Markdown 和打印为 PDF。未配置 AI 密钥或模型未能生成方案时，可保留已确认的需求并整理询价单。 |

### 示例：给培训教室配设备

> 为 1 间 11–20 人的培训教室配设备，总预算 3–5 万元。已有显示屏，墙面不能打孔，所有设备须有线连接。

系统会记录预算和房间数量，并在最后确认已有设备和安装限制。相应方案可以复用原显示屏，通过有线 HDMI 接入，配置有线话筒与落地音箱，并将投屏切换、逐路试音和走线检查写入验收要点。方案报价为预算估算，最终配置和费用以供应商确认为准。

## 源码结构

| 文件 | 职责 |
| --- | --- |
| [server.py](server.py) | Python HTTP 服务，提供网页和聊天接口，调用 DeepSeek、核算金额并校验方案。 |
| [procurement_flow.py](procurement_flow.py) | 解析用户回答，记录采购字段并决定下一问。 |
| [static/index.html](static/index.html)、[static/style.css](static/style.css) | 网页结构与样式。 |
| [static/app.js](static/app.js) | 对话交互、需求侧栏、方案展示、浏览器存储与导出。 |
| [test_procurement_flow.py](test_procurement_flow.py) | 对话流程、预算计算与约束校验的回归测试。 |
| [.devcontainer/](.devcontainer/) | 在 GitHub Codespaces 中启动服务并转发端口。 |

## 运行方法

### 在 GitHub Codespaces 运行

打开仓库，点击 **Code → Codespaces → Create codespace on main**。环境启动后，应用会自动运行。若网页未自动打开，在 **Ports** 面板打开 **设备采购助手（8765）**。

默认可体验需求采集和询价单。要生成 AI 三档方案，在 [GitHub Codespaces Secrets](https://github.com/settings/codespaces) 中添加 `DEEPSEEK_API_KEY`，授权本仓库访问，再重启 Codespace。

### 下载到本地运行

需要 Python 3，无需安装第三方 Python 库。可以通过 Git 克隆源码：

```sh
git clone https://github.com/shuishuidmw/procurement-assistant.git
cd procurement-assistant
python server.py
```

也可以在仓库点击 **Code → Download ZIP**，解压后进入项目目录运行 `python server.py`。Windows 用户可以双击 `启动采购助手.bat`。服务启动后，打开 [设备采购助手](http://localhost:8765/)。

如需启用 AI，在启动前设置环境变量 `DEEPSEEK_API_KEY`，或在项目根目录创建本地 `config.json`：

```json
{
  "api_key": "在本地填写你的 DeepSeek API 密钥"
}
```

`config.json` 已加入 Git 忽略规则。服务器部署时，可通过 Nginx 等反向代理将请求转发到 Python 服务监听的 `127.0.0.1:8765`。

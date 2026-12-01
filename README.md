# 🔎 RiskCite · 知险有据

RiskCite 是一个基于 RAG（检索增强生成）的企业风险初筛工具。评估时会检索上传材料和法规，报告保留引用的原文与出处，并列出待补材料。

[🚀 快速开始](#-快速开始) · [📚 RAG 与知识库](#-rag-与知识库) · [⚙️ 模型配置](#-模型配置)

## 🚀 快速开始

环境要求为 Git、Python 3.12+ 和 Node.js（推荐 LTS）。

### 1. 启动后端

**Windows（PowerShell）**

```powershell
git clone https://github.com/K4-23/RiskCite.git
cd RiskCite
if (-not (Test-Path -LiteralPath env)) { Copy-Item env.example env }
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

<details>
<summary>macOS / Linux</summary>

```bash
git clone https://github.com/K4-23/RiskCite.git
cd RiskCite
[ -e env ] || cp env.example env
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

</details>

已有仓库时，从复制配置文件开始。后端默认监听 `127.0.0.1:8000`。

### 2. 启动前端

另开一个终端，从仓库根目录执行：

```bash
cd frontend
npm ci
npm run dev
```

前端启动后，从浏览器打开 [http://localhost:5173](http://localhost:5173)。

## 📂 使用

在「新建评估」中上传商业计划书、产品说明或技术文档。支持 PDF、Word（.docx）、Excel（.xlsx）、TXT、Markdown 和 CSV 等格式。扫描 PDF 需先做文字识别。

报告的「发现清单」可查看引文出处，缺少的材料列在「追问与整改」。同一企业再次评估后，可以在「历史对比」查看变化。正式结论需人工复核。

## 📚 RAG 与知识库

企业材料按评估单独建索引，用中文 BM25 检索。引用带文件名和原文位置，可定位到页码、段落或表格行。

法规库和案例库存放在 Chroma 中，支持 BM25 和可选的向量召回。法规检索可配置重排，引用会带上库里已有的条号、版本和生效日期。案例用于报告中的同类对照。

法规和案例在「知识库」中自行导入。 [法规模板](docs/law-template.md) · [案例模板](docs/case-template.md)

## ⚙️ 模型配置

编辑仓库根目录的 `env`，配置后重启后端。 [配置样例](env.example)

| 配置项 | 用途 |
| --- | --- |
| `LLM_API_KEY`、`LLM_MODEL` | 模型服务密钥和模型名称。密钥留空时仍可上传材料并生成报告，风险域显示为「未核查」。 |
| `LLM_BASE_URL` | 自定义 OpenAI 兼容端点。留空时使用 OpenAI 默认端点。 |
| `TOOL_CALLING` | 服务不支持原生工具调用时设为 `0`，仍可使用 JSON 工具调用流程。 |
| `EMBEDDING_*`、`RERANKER_*` | 可选，用于知识库向量检索和候选结果重排。 |

使用远程模型时，用于分析的材料片段会发往配置的端点。

## 🧪 开发与测试

后端使用 FastAPI，前端使用 React 和 Vite。开发时 Vite 将 `/api` 转发到 `127.0.0.1:8000`。 [API 文档](http://127.0.0.1:8000/docs)

在 `backend/` 目录运行后端测试。测试使用独立的数据目录和离线配置。

```powershell
.\.venv\Scripts\python.exe -m pytest
```

macOS 和 Linux 使用 `.venv/bin/python -m pytest`。在 `frontend/` 运行 `npm run build` 可生成前端构建产物，后端重启后可通过 [http://127.0.0.1:8000](http://127.0.0.1:8000) 直接访问。

默认数据目录为 `backend/.data/`（报告、上传文件、日志）和 `backend/.chroma/`（知识库索引）。

## 📄 许可证

[Apache-2.0](LICENSE)

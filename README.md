# 🔎 RiskCite · 知险有据

RiskCite 用于企业尽调的风险初筛。上传商业计划书、产品说明或技术文档，可生成附有材料引用的风险报告。

[🚀 快速开始](#-快速开始) · [📂 使用流程](#-使用流程) · [⚙️ 模型配置](#-模型配置) · [🧪 开发与测试](#-开发与测试)

---

## 📋 报告里有什么

- **📌 风险发现**　梳理数据合规、知识产权、融资等风险，标明本次核查范围。
- **📎 原文引用**　定位材料页码、段落或表格行。引用法规时附条文出处和已有的版本信息。
- **🗂️ 评估记录**　列出待补材料，可对比同一企业的往期报告。本次缺少复查依据的事项标记为「未复查」。

> **报告示例 · 数据出境核查**
>
> - **材料原文**　「生产服务部署在新加坡。」（《系统架构说明》第 4 页）
> - **待补材料**　该服务接收的数据字段清单。

## 🚀 快速开始

需要 Git、Python 3.12+ 和 Node.js（建议使用受支持的 LTS 版本）。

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

已有仓库可从配置步骤开始。

后端默认监听 `127.0.0.1:8000`。首次启动可以留空模型密钥，先验证上传和报告生成。配置模型后，重启后端即可运行风险核查。

### 2. 启动前端

另开一个终端，从仓库根目录执行：

```bash
cd frontend
npm ci
npm run dev
```

打开 [http://localhost:5173](http://localhost:5173)，点击「新建评估」。

## 📂 使用流程

1. 首次使用时，按需上传法规和案例。 [法规模板](docs/law-template.md) · [案例模板](docs/case-template.md)
2. 点击「新建评估」，上传 PDF、Word（.docx）、Excel（.xlsx）、文本、Markdown 或 CSV 等文件。纯图片 PDF 需先做文字识别。
3. 打开报告，在「发现清单」核对引文，到「追问与整改」看还要补哪些材料。同一企业的往期报告可以在「历史对比」里查看。正式结论还要结合材料人工复核。

## ⚙️ 模型配置

编辑仓库根目录的 `env`，可参考 [配置样例](env.example)。

| 配置项 | 用途 |
| --- | --- |
| `LLM_API_KEY`、`LLM_MODEL` | 填写模型服务密钥和模型名称，启用风险核查。密钥留空时，报告将风险域标为「未核查」。 |
| `LLM_BASE_URL` | 自定义 OpenAI 兼容端点。留空时使用 OpenAI 默认端点。 |
| `TOOL_CALLING` | 服务不支持原生工具调用时设为 `0`，仍可使用 JSON 工具调用流程。 |
| `EMBEDDING_*`、`RERANKER_*` | 可选，用于知识库向量检索和候选结果重排。 |

配置远程模型服务后，用于分析的材料片段会发送至所配置的端点。默认数据目录为 `backend/.data/`（报告、上传文件和日志）与 `backend/.chroma/`（知识库索引）。

## 🧪 开发与测试

- [`backend/`](backend) 使用 FastAPI 提供评估和知识库接口，服务启动后可访问 [API 文档](http://127.0.0.1:8000/docs)。
- [`frontend/`](frontend) 使用 React 和 Vite。开发服务器默认将 `/api` 转发到 `127.0.0.1:8000`。

在 `backend/` 目录运行后端测试。测试使用独立的数据目录和离线配置。

```powershell
.\.venv\Scripts\python.exe -m pytest
```

macOS 和 Linux 使用 `.venv/bin/python -m pytest`。在 `frontend/` 运行 `npm run build` 可生成前端构建产物，后端重启后可通过 [http://127.0.0.1:8000](http://127.0.0.1:8000) 直接访问。

## 📄 许可证

[Apache-2.0](LICENSE)

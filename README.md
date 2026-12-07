# LightAgent

轻量级、**可真实运行**的 AI Agent 与双模式工作流（Workflow / Chatflow）开发平台：可视化编排节点、构建 RAG 知识库、接入多供应商模型、挂载工具，并将应用发布为免登录独立 Web 应用或开放 API。

- **开箱即用**：本地模式默认使用 SQLite + 进程内后台任务，无需安装 Docker 或 PostgreSQL 即可启动全部核心功能
- **双模式编排**：支持 Workflow（单次结构化输入输出）与 Chatflow（多轮对话流 + 对话记忆）可视化画布编排与单节点调试
- **发布即服务**：发布时冻结快照，一键生成免登录公开 Web 应用（`/app/workflow/:token`、`/app/chat/:token`）与独立 API Key 接口
- **完整可观测**：内置工作流专属运行日志、监测大盘（成功率/活跃用户/Token 拆分/按日趋势）与全局调用日志中心

## 目录

- [技术栈总览](#技术栈总览)
- [核心功能模块](#核心功能模块)
- [快速开始（本地开发模式）](#快速开始本地开发模式)
- [Docker Compose 部署（生产形态）](#docker-compose-部署生产形态)
- [对外 API 调用示例](#对外-api-调用示例)
- [项目目录结构](#项目目录结构)
- [测试与验收](#测试与验收)
- [已知限制与路线图](#已知限制与路线图)
- [延伸文档](#延伸文档)

---

## 技术栈总览

| 层级 | 技术选型 |
| --- | --- |
| 后端框架与数据 | Python 3.11+、FastAPI (`0.115.6`)、SQLAlchemy 2.x (`async`)、Alembic (`1.14.0`)、Pydantic v2 |
| 数据库与缓存 | SQLite（本地开发默认）/ PostgreSQL 16 + pgvector（生产形态）、Redis 7 |
| 安全与流式通信 | PyJWT、Fernet 对称加密（API Key 加密落库）、SHA-256（开放密钥哈希）、`sse-starlette` |
| 前端框架与 UI | Vue 3 (`3.5`)、TypeScript (`5.7`)、Vite (`5.4`)、Naive UI、Tailwind CSS、Pinia、Vue Router |
| 可视化与交互 | Vue Flow (`@vue-flow/core` / `background` / `controls` / `minimap`)、ECharts、Monaco Editor、`@remixicon/vue` |
| 核心执行引擎 | 自研 DAG 工作流/对话流引擎（12 种可执行节点 + 便签节点）、Agent Runtime（Tool Calling / ReAct）、RAG 检索流水线 |
| 部署与反代 | Docker Compose（6 服务）+ Nginx 边缘反向代理（`/api/` 关闭 SSE 缓冲，`proxy_read_timeout 600s`） |

---

## 核心功能模块

### 工作空间 Dashboard

- 核心统计卡片：应用 / 工作流 / 对话流 / 已发布数 / 知识库 / 运行次数 / Token 消耗
- 可视化图表：近 7 天调用趋势、模型使用分布
- 快捷视图：最近工作流、最近运行记录与快速入口（含 Loading / Empty / Error 三态）

### 工作流 & 对话流编排（Workflow / Chatflow）

- **双模式支持**：
  - `workflow`：面向自动化任务与批处理的单次结构化输入输出编排
  - `chatflow`：面向多轮交互场景的对话流编排，支持 `{{sys.query}}` 与对话记忆窗口
- **可视化画布**：基于 Vue Flow 的三栏编辑器，支持连线插入节点、便签节点（`WorkflowNoteNode`）、自动布局、撤销/重做、图结构与环路校验、单节点独立调试运行、Chatflow 右侧实时对话预览，以及历史版本保存与恢复
- **变量体系**：支持 `{{node_id.field}}` 上游节点引用、`{{sys.query}}` 系统变量、环境变量（`environment_variables`）与会话变量（`conversation_variables`）
- **12 种可执行节点**：

| 分类 | 节点类型 | 名称 | 说明 |
| --- | --- | --- | --- |
| 核心 | `start` | 开始 | 定义工作流启动输入参数与系统变量 |
| 核心 | `llm` | LLM | 调用大语言模型（支持对话记忆、提示词模板与参数调优） |
| 核心 | `knowledge` | 知识检索 | 从绑定的知识库检索相关文本切片 |
| 核心 | `answer` | 直接回复 | 输出对话流回复内容，支持 SSE 流式输出 |
| 核心 | `end` | 结束 | 定义 Workflow 结束与结构化输出映射 |
| 逻辑 | `question_classifier` | 问题分类器 | 基于大模型识别意图并路由至不同下游分支 |
| 逻辑 | `condition` | 条件分支 | 按 IF / ELIF / ELSE 条件拆分执行路径 |
| 转换 | `code` | 代码执行 | 基于 AST 白名单的安全沙箱表达式求值与数据转换 |
| 转换 | `template` | 模板转换 | 使用变量模板拼装多路字段为目标文本 |
| 转换 | `variable_aggregator` | 变量聚合器 | 将多路分支变量聚合为统一输出变量 |
| 转换 | `variable` | 变量赋值 | 向会话变量或上下文变量写入计算结果 |
| 工具 | `http` | HTTP 请求 | 向外部接口发起 HTTP 请求（内置 SSRF 防护） |

### 发布、访问入口与独立 Web 应用

- **版本快照隔离**：发布工作流时冻结 `published_graph` 与 `published_features` 快照，线上用户与开放 API 默认运行已发布快照，草稿编辑互不干扰
- **访问入口管理**（`/workflows/:id/access-point`）：集中控制 Web 应用与开放 API 启停、编辑站点配置、重置 `site_token`、管理工作流独立 `WorkflowApiKey`（密钥仅创建时明文展示一次，数据库仅存哈希）
- **免登录公开 Web 应用**：
  - Workflow 模式：`/app/workflow/:token`（支持表单传参、单次与流式运行）
  - Chatflow 模式：`/app/chat/:token`（支持 SSE 流式对话、多会话持久化、会话列表、重命名与删除）

### 运行日志与监测大盘

- **工作流专属日志**（`/workflows/:id/logs`）：支持按状态、来源、关键词、时间范围筛选运行记录，查看节点级输入输出与执行轨迹
- **工作流监测大盘**（`/workflows/:id/overview`）：支持自定义日期范围聚合总运行数、成功率、活跃用户、Prompt/Completion Token 拆分、平均延迟、平均交互次数，以及按日趋势与来源分布图表
- **全局运行日志中心**（`/logs`）：统一检索 Agent / Workflow / LLM 三类运行日志与耗时、Token 统计

### 知识库（RAG）

- **三步式创建向导**：数据源上传（文件或纯文本录入）→ 分段清洗、索引模式与检索配置（支持创建前 `/estimate-chunks` 实时切片预览）→ 异步索引进度跟踪
- **多格式文档解析**：支持 PDF、DOCX、TXT、Markdown、HTML
- **双索引模式**：
  - **高质量模式**：基于 Embedding 模型向量化，支持向量检索、全文检索与混合检索
  - **经济型模式**：纯关键词分词与中文 bigram 打分检索，**无需配置 Embedding 模型即可直接体验**
- **文档与分段管理**：支持固定长度 / 段落 / 标题 / 自定义分隔符 4 种切片策略；异步流水线状态流转（`waiting → parsing → splitting → indexing → completed/failed`）；支持文档启停/归档/重索引、分段增删改（修改后自动重新向量化）、召回测试与最近查询记录回溯

### 模型管理

- **统一 Provider 抽象**（`BaseLLMProvider`）：内置 **9 类供应商预设**：
  - DeepSeek（`deepseek-chat` / `deepseek-reasoner`）
  - OpenAI（`gpt-4o` / `gpt-4o-mini` / `o3-mini` / Embedding / Whisper / TTS）
  - 通义千问 DashScope（`qwen-plus` / `qwen-max` / `qwen-turbo` / `qwq-plus` / `text-embedding-v3`）
  - 智谱 AI（`glm-4-plus` / `glm-4-flash` / `embedding-3`）
  - Moonshot (Kimi)（`moonshot-v1-32k` / `moonshot-v1-128k`）
  - 硅基流动 SiliconFlow（`DeepSeek-V3` / `DeepSeek-R1` / `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3`）
  - Ollama（本地私有部署，无需 API Key）
  - OpenRouter（多模型聚合网关）
  - 自定义 OpenAI 兼容接口（vLLM / OneAPI / LiteLLM 等，支持多实例）
- **密钥与配置管理**：API Key 采用 Fernet 加密存储并脱敏展示；支持连接测试、远程模型同步与批量导入；支持按 `llm` / `embedding` / `rerank` / `speech2text` / `tts` 五类配置系统默认模型

### 工具管理 & Agent Runtime

- **Tool Registry & 6 个内置工具**：
  - `current_time`（当前时间）
  - `date_calc`（日期计算）
  - `math_calc`（数学计算）
  - `http_request`（HTTP 请求，含 SSRF 内网防护）
  - `json_query`（JSON 解析）
  - `text_process`（文本处理）
- **自定义 HTTP 工具**：可视化配置接口地址、请求方法与参数并自动转换为 Function Calling Schema，支持在线测试与 SSRF 防护
- **Agent Runtime**：原生 Tool Calling 优先，ReAct 文本解析兜底；受控的最大步数、最大工具调用次数与超时控制

### 界面与主题系统

- **全局明暗主题**：支持浅色 / 深色 / 自动跟随系统三态切换（`stores/theme.ts` + 首屏防闪烁脚本）
- **统一设计语言**：品牌主色 `#184CFF`，`4px / 6px / 8px` 分层圆角；全局统一封装图标组件 `LaIcon`（基于 `@remixicon/vue`）、可拖拽弹窗 `VModal` 与自适应图表 `VEcharts`；登录页 `/login` 采用深色 HUD 风格设计
- 详细视觉规范与页面覆盖规则见 [design-system/README.md](design-system/README.md)、[design-system/lightagent/MASTER.md](design-system/lightagent/MASTER.md) 与 [design-system/lightagent/pages/login.md](design-system/lightagent/pages/login.md)

---

## 快速开始（本地开发模式）

> 环境要求：**Python 3.11+**、**Node.js 18+**。本地默认使用 SQLite（`./data/lightagent.db`）和进程内后台任务，无需 Docker 或 PostgreSQL 即可启动。

### 1. 启动后端

```bash
cd backend
cp .env.example .env          # Windows CMD: copy .env.example .env
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# 或 python -m uvicorn app.main:app --reload --port 8000
```

<details>
<summary><b>Windows 常见问题：提示 “pip 不是内部或外部命令” / 下载超时</b></summary>

1. **找不到 `pip`**：说明当前 Shell 未激活虚拟环境，或 Python `Scripts` 目录不在 PATH 中。可直接通过虚拟环境解释器执行：

   ```bat
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. **下载缓慢或超时**：可切换国内镜像源：

   ```bat
   .venv\Scripts\python.exe -m pip install -r requirements.txt ^
     -i https://pypi.tuna.tsinghua.edu.cn/simple
   ```

3. **找不到 `uvicorn`**：同理使用解释器模块启动：

   ```bat
   .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```

</details>

后端首次启动会自动建表、迁移新增字段、注册内置工具，并创建默认管理员账号：

| 字段 | 默认值 |
| --- | --- |
| 用户名 | `admin` |
| 密码 | `admin123` |

- Swagger API 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health

### 2. 启动前端

```bash
cd frontend
cp .env.example .env          # 可选，默认 VITE_API_BASE=/api/v1（走 Vite 开发代理）
npm install
npm run dev
```

打开 http://127.0.0.1:5173 ，使用 `admin / admin123` 登录。

### 3. 首次体验路径

1. **配置模型**：登录后台 → 进入「模型管理」，选择 `DeepSeek`（或硅基流动 / 通义千问 / Ollama 等任意预设），填入 API Key、点击测试连接并配置系统默认 LLM 模型。
2. **编排与调试工作流**：进入「工作流」→ 新建 `Workflow` 或 `Chatflow`，在画布中编排节点或使用默认模板，点击运行查看实时流式输出与节点执行详情。
3. **发布与对外访问**：在工作流内点击「发布」冻结版本快照，进入「访问入口」即可打开免登录 Web 应用链接，或生成 API Key 通过开放接口调用。
4. **构建知识库（可选）**：进入「知识库」→ 通过三步向导上传文档并实时预览切片；未配置 Embedding 模型时可选「经济型」模式体验关键词检索，配置 Embedding 模型后可使用高质量向量/混合检索并接入工作流「知识检索」节点。

---

## Docker Compose 部署（生产形态）

```bash
cp backend/.env.example backend/.env
# 请务必修改 backend/.env 中的 SECRET_KEY 为随机安全字符串
docker compose up -d --build
```

启动后访问 http://localhost:8080 （默认管理员账号 `admin / admin123`）。

### 服务架构（6 个容器）

| 服务 | 镜像 / 构建 | 说明 |
| --- | --- | --- |
| `postgres` | `pgvector/pgvector:pg16` | PostgreSQL 16 数据库（已启用 pgvector 扩展） |
| `redis` | `redis:7-alpine` | AOF 持久化缓存，预留分布式任务协调能力 |
| `backend` | `./backend` | FastAPI 服务，启动前自动执行 `alembic upgrade head` |
| `worker` | `./backend` | 独立后台任务进程（`python -m app.tasks.worker`），负责文档解析/切片/向量化 |
| `frontend` | `./frontend` | 多阶段构建静态产物（`VITE_API_BASE=/api/v1`） |
| `nginx` | `nginx:1.27-alpine` | 边缘反代统一入口（8080 端口），`/api/` 已关闭缓冲以支持 SSE |

### 数据库迁移命令

```bash
# 容器启动时已自动执行；手动执行迁移：
docker compose exec backend alembic upgrade head

# 生成新的迁移脚本：
docker compose exec backend alembic revision --autogenerate -m "describe_change"
```

### 核心环境变量

| 变量 | 所在文件 | 说明 | 默认值 / 示例 |
| --- | --- | --- | --- |
| `SECRET_KEY` | `backend/.env` | JWT 签名与 Fernet 密钥派生基础（生产务必修改） | `change-me-to-a-random-32-byte-string-please` |
| `DATABASE_URL` | `backend/.env` | 异步数据库连接串 | `sqlite+aiosqlite:///./data/lightagent.db`（Docker 下自动注入 PostgreSQL） |
| `REDIS_URL` | `backend/.env` | Redis 连接串（留空则使用进程内调度） | 空（Docker 下为 `redis://redis:6379/0`） |
| `CORS_ORIGINS` | `backend/.env` | 允许跨域的来源列表（逗号分隔） | `http://localhost:5173,http://127.0.0.1:5173` |
| `STORAGE_DIR` | `backend/.env` | 上传文档本地存储目录 | `./storage` |
| `MAX_UPLOAD_MB` | `backend/.env` | 单文件上传大小限制（MB） | `50` |
| `LLM_TIMEOUT_SECONDS` | `backend/.env` | 模型请求超时时间（秒） | `120` |
| `SSRF_ALLOW_PRIVATE` | `backend/.env` | 是否允许 HTTP 节点/工具访问私网地址 | `false` |
| `VITE_API_BASE` | `frontend/.env` | 前端请求的 API 基础路径 | `/api/v1` |

---

## 对外 API 调用示例

鉴权支持 `Authorization: Bearer <API_KEY>` 或 `X-API-Key: <API_KEY>`。

### 1. 调用已发布工作流（Workflow / Chatflow）

```bash
curl -X POST http://localhost:8000/api/v1/open/workflows/<WORKFLOW_ID>/run \
  -H "Authorization: Bearer <WORKFLOW_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"query": "你好，介绍一下这个工作流"}, "stream": false}'
```

### 2. 调用已发布应用对话接口

```bash
curl -X POST http://localhost:8000/api/v1/open/<APP_ID>/chat-messages \
  -H "Authorization: Bearer <APP_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"query": "你好，介绍一下你能做什么", "session_id": "user-001", "stream": false}'
```

> 使用 Docker Compose 部署时，请将地址端口从 `8000` 替换为 `8080`。

---

## 项目目录结构

```text
LightAgent/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # 11 个路由模块：auth / dashboard / applications / agent / models / knowledge / tools / workflows / logs / public / webapp
│   │   ├── core/            # 配置、数据库与自动列迁移、安全与加密、异常、日志、统一响应、种子数据
│   │   ├── models/          # SQLAlchemy 数据模型（25 张业务表）
│   │   ├── schemas/         # Pydantic v2 请求与响应校验模型
│   │   ├── services/        # agent / workflow / knowledge / tools / workspace 等业务逻辑层
│   │   ├── engines/         # workflow_engine、12 种 nodes、agent_runtime、variable_resolver、safe_eval
│   │   ├── providers/       # base、deepseek、openai_compatible、registry（9 类供应商预设）
│   │   ├── tool_registry/   # 工具注册中心、6 个内置工具、自定义 HTTP 工具
│   │   ├── tasks/           # worker（异步文档解析/切片/向量化）
│   │   └── main.py          # FastAPI 应用入口
│   ├── migrations/          # Alembic 数据库迁移脚本
│   ├── tests/               # 自动化测试套件（50 个单元与集成测试）
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/             # Axios 封装、SSE 流式读取与业务接口
│   │   ├── components/      # common（LaIcon / VModal / VEcharts 等）/ agent / models / workflow
│   │   ├── directives/      # 全局自定义指令（v-drag / v-loading）
│   │   ├── layouts/         # 主后台布局（MainLayout.vue）
│   │   ├── router/          # 路由守卫与后台/独立 Web 应用路由
│   │   ├── stores/          # Pinia 状态管理（user / theme）
│   │   ├── styles/          # Tailwind 与全局主题 CSS 变量覆盖
│   │   ├── types/           # TypeScript 类型定义
│   │   ├── utils/           # Markdown 渲染、拖拽、格式化工具
│   │   └── views/           # dashboard / workflow / knowledge / tools / models / logs / settings / webapp / auth 等页面
│   ├── .env.example
│   └── package.json
├── design-system/           # UI 设计系统规范（MASTER.md 与页面覆盖规则）
├── docs/                    # 架构、数据库、API 与演进路线文档
├── nginx/nginx.conf         # 边缘反向代理配置
└── docker-compose.yml       # 生产级多容器编排配置
```

---

## 测试与验收

### 自动化测试与构建检查

```bash
# 1. 后端测试（Windows）
cd backend
.venv\Scripts\python.exe -m pytest -q
# macOS / Linux: pytest -q
# 当前覆盖：50 passed（SSRF 防护、受限表达式、Agent Runtime、DAG 工作流引擎、知识库解析切片与索引、API 集成）

# 2. 前端类型检查与生产构建
cd frontend
npm run build
```

### 手工验收路径

1. **登录与主题**：访问 `/login` 使用 `admin / admin123` 登录，进入「系统设置」或侧边栏切换浅色 / 深色 / 自动主题。
2. **模型配置**：在「模型管理」添加供应商与模型，点击「测试连接」通过并设置系统默认模型。
3. **双模式编排与调试**：在「工作流」创建 Workflow 与 Chatflow，测试单节点调试、流式对话预览、变量传递与条件分支。
4. **发布与独立 Web 应用**：点击「发布」→ 进入「访问入口」打开 `/app/workflow/:token` 或 `/app/chat/:token`，验证免登录访问与 Chatflow 多轮会话持久化。
5. **知识库与检索**：通过三步向导上传文档并实时预览切片，完成后执行召回测试并查看查询记录。
6. **日志与监测大盘**：在工作流「日志」「监测」页以及全局「运行日志」中心核对运行轨迹、Token 拆分与统计图表。
7. **开放 API 调用**：在「访问入口」启用 API 并生成 Key，使用 `curl` 验证 `/api/v1/open/workflows/<WORKFLOW_ID>/run` 返回正常。

---

## 已知限制与路线图

### 已知限制

1. **高质量向量索引依赖外部 Embedding 模型**：DeepSeek 暂不提供 Embedding 接口；未配置 Embedding 模型时可先使用「经济型」知识库体验关键词检索，或搭配硅基流动 / 通义千问 / 智谱 AI / Ollama / OpenAI 兼容 Embedding 模型使用高质量模式。
2. **向量相似度当前在应用层计算**：`backend/app/services/knowledge/index.py` 当前在应用层计算余弦相似度以保持 SQLite 与 PostgreSQL 行为一致；大规模向量数据时建议下推至 pgvector `<=>` 运算符与 HNSW 索引。
3. **异步任务调度形态**：本地开发使用进程内后台任务；Docker 形态由独立 `worker` 通过数据库轮询消费文档入库任务（已预留 Redis，可平滑接入 Celery）。
4. **`code` 节点沙箱限制**：当前采用 AST 白名单受限表达式求值（禁用 `eval` / `exec`），不支持执行任意 Python 脚本；如需完整代码执行环境建议接入独立沙箱容器。
5. **未完整闭环能力**：多工作空间细粒度 RBAC 权限控制、MCP 工具协议接入，以及 Rerank 重排模型在检索链路中的实际推理调用（当前系统默认模型已预留 `rerank` 类型）尚待补齐。

### 下一步路线图

- pgvector 原生 `<=>` + HNSW 向量检索下推与 RRF 混合重排
- 接入 Rerank 模型重排与 MCP（Model Context Protocol）工具生态
- Celery + Redis 分布式异步文档流水线与并发限流
- 工作流循环 / 迭代与子流程（Sub-workflow）节点
- 多工作空间成员协作与细粒度 RBAC 权限

---

## 延伸文档

- 系统架构设计：[docs/architecture.md](docs/architecture.md)
- 数据库与 ER 说明：[docs/database.md](docs/database.md)
- API 规范说明：[docs/api.md](docs/api.md)
- 阶段计划与演进：[docs/roadmap.md](docs/roadmap.md)
- 前端设计系统：[design-system/README.md](design-system/README.md)

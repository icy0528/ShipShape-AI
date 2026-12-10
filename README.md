# ShipShape AI

面向 Vibe Coding 项目的 AI 工程审查与整改平台。

> 让 AI 写出来的软件，不止能运行，还能经受真实使用。

当前版本 **0.7.0 / Phase 7**。

本次 MVP 交付增强：**已验证修复补丁下载 + SARIF 2.1.0 导出**。
报告页可下载可用 `git apply` 应用的补丁；只包含审批绑定的源代码变更。

```bash
bash scripts/start_demo.sh
```

上面的启动脚本需要 Docker / Compose v2，首次输入演示账号密码。
[三分钟 Demo](docs/DEMO.md) · [开源借鉴与接口说明](docs/OPEN_SOURCE_REFERENCES.md) ·
[CodeBuddy 实操指引](docs/CODEBUDDY_WORKFLOW.md) · [本次实际验证](docs/VALIDATION.md)


本仓库完成 **Phase 0–7**：工程骨架、ZIP 导入、技术栈识别、Bandit/Ruff 扫描、LangGraph 多 Agent 审查、审批中断/恢复、隔离副本补丁、真实测试/复扫、审计、架构蓝图与报告导出，以及生产化加固、端到端验收和演示文档。在此基础上完成 **M1–M8**：结构审查与架构约定、AI 证据解读、人工方案审批、规则准确率评测、CI 增量门禁，以及依赖与供应链扫描（离线 OSV 快照、CycloneDX SBOM、`dependency-ci`）。

单账号认证 + 项目所有权隔离已实现；仍无多租户/RBAC、独立容器沙箱与完整生产授权体系，不得直接公网暴露。

**Fork 后快速启动：** [`docs/QUICKSTART.md`](docs/QUICKSTART.md)。Docker 环境不包含 `.env`、API Key、数据库数据或上传项目，需要在本机创建。

**一键应用镜像 / CNB 预览：** [`docs/CNB_PREVIEW.md`](docs/CNB_PREVIEW.md)。`Dockerfile.allinone` 包含 PostgreSQL、FastAPI 和前端，`.cnb.yml` 使用 onlyPreview 直接打开 `8686`。

---

## 1. 当前阶段完成了什么

**Phase 1 — 工程底座**：FastAPI 分层、配置、日志脱敏、统一响应/错误、异步 PostgreSQL + Alembic、健康检查、Compose。

**Phase 2 — 项目导入**：安全 ZIP 解压、隔离存储、技术栈画像、项目列表/详情。

**Phase 3 — 确定性扫描**：Bandit/Ruff、数据库队列、worker、Finding 持久化、风险过滤与扫描工作台。

**Phase 4 — 多 Agent 审查**：统一 LLM Provider、四个 Agent、LangGraph + Postgres checkpointer、风险归并、修复计划、SSE。

**Phase 5 — 审批、隔离执行与验证**：

- 策略引擎：L0–L3；Phase 5 对所有结构化补丁要求 L2 审批，路径越界/敏感文件为 L3 禁止。
- 审批模型：绑定 scan、plan、plan_version、action_hash、过期时间；审批后仍需显式恢复工作流。
- LangGraph `interrupt` / `Command(resume)`：扫描暂停为 `waiting_for_approval`，重启后审批记录与 checkpoint 不丢失。
- 审批 API：列表、批准/拒绝、恢复；拒绝、过期、动作摘要篡改、重复恢复都会被阻止。
- 结构化补丁：当前仅对 **Ruff F401 单行未使用导入**生成删除补丁；其他问题只给人工建议。
- 受限执行器：隔离文件副本、固定命令（compileall / pytest）、最小环境、CPU/内存/文件大小限制、超时杀进程组。
- 验证：真实运行命令、对修改文件复扫、更新 Finding 状态；原始项目文件始终不变。
- 审计：审批、策略、补丁、验证写入 `audit_events`。
- 前端：审批中心、扫描页审批/补丁/验证面板、恢复工作流按钮。

**Phase 6 — 架构蓝图与审查报告**：

- 确定性架构蓝图：当前/目标状态、原则、分层、条件性中间件建议、实施顺序、验收标准、风险与限制。
- 每项中间件包含触发条件、成本、替代方案与证据；不要求一次性引入 Redis、队列或限流。
- 报告聚合：扫描范围、工具、发现、Agent、审批、补丁、验证、剩余风险、未验证项、蓝图和修复前后差异。
- 报告 API + 前端 Workspace 报告标签；支持 Markdown/JSON 下载与打印。
- 差异区分“已验证修复”“不再出现”“新增”“仍开放”；不把“不再出现”冒充已验证修复。
- 结论明确不是安全认证，不代表可以上线。

**Phase 7 — 生产化收尾**：

- 端到端验收测试：导入 → 扫描 → 待审批 → 批准 → 隔离补丁 → pytest/compileall/复扫 → 报告/导出。
- 安全响应头：`X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`、`CORP`。
- 生产配置检查：生产模式默认关闭 `/docs`/OpenAPI，拒绝通配 CORS 与默认数据库密码；`scripts/check_production.py`。
- 工作区保留/清理：启动时清理超过保留期且非符号链接的副本，数据库记录不删除。
- 可重复演示：`docs/DEMO.md`、`scripts/make_demo_zip.py`、Makefile 目标。
- 错误恢复：待审批记录 + checkpoint 持久化；运行中重启重新入队。

**M8 — 依赖与供应链扫描**：

- 解析 Python（requirements、pyproject、Pipfile.lock）、npm（package-lock）和 Maven（pom.xml）清单，只读取文件，不安装依赖。
- 仅对精确锁定版本做漏洞匹配；范围声明会标记为未锁定，不产生虚假结论。
- 默认使用内置 OSV 离线快照；`DEPENDENCY_OSV_ONLINE=true` 时查询 OSV 并写入本地缓存，失败自动回退。
- 生成 `dep.vulnerability` 与可选 `dep.license` Finding，包含修复版本和来源通告。
- 每次扫描生成 CycloneDX SBOM，可通过 `GET /api/v1/scans/{id}/sbom` 下载。
- CLI：`python -m app.cli dependency-ci --path . --fail-on high`，支持离线/在线与许可证拒绝列表。
- 前端新增“依赖”标签：依赖数、漏洞、生态、许可证、清单与 SBOM 下载。

### MVP 之后仍建议补强

| 内容 | 说明 |
| --- | --- |
| 多租户/RBAC | P0 已实现账号认证与项目所有权；跨租户角色/审批权限矩阵仍未实现 |
| 独立执行器 | 文件副本 + 固定命令不是容器/内核沙箱，网络未强制禁用 |
| 依赖数据源 | 已接入离线 OSV 快照与在线开关；完整 pip-audit/npm audit/许可证库仍建议受控扩展 |
| 自动化浏览器 E2E | 当前用 Playwright 人工渲染 + 后端 E2E 测试 |

自动补丁范围很窄，必须人工复核；0 条发现不代表安全。

---

## 2. 系统架构

```
React 工作台
  │ REST + SSE
  ▼
FastAPI
  ├── projects / scans / approvals / remediation / patches / verification
  ├── ScanWorker（数据库队列，单进程）
  ├── ScanRunner
  │     ├── Bandit / Ruff（固定 argv 子进程）
  │     └── WorkflowService（LangGraph + AsyncPostgresSaver）
  │           └── intake → inspect → deterministic results
  │               → 4 Agents → consolidate → plan
  │               → policy_gate ──审批中断/恢复──► execute_approved
  ├── Policy Engine
  ├── RestrictedExecutor（隔离副本 + 固定命令）
  ├── BlueprintService / ReportService（确定性蓝图、差异、Markdown）
  ├── SecurityHeaders + production guards
  ├── Workspace retention cleanup
  └── ScanEventService（持久化 SSE）
  ▼
PostgreSQL 业务表 + checkpoint 表 + architecture_blueprints
```

---

## 3. 技术栈

- Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2.x（asyncpg）、Alembic。
- LangGraph 1.2.16、langgraph-checkpoint-postgres 3.2.0、psycopg 3.3.6。
- Bandit 1.9.4、Ruff 0.17.1；pytest 用于执行副本内测试。
- React 18、TypeScript 5、Vite 5、React Router 7、TanStack Query 5、Tailwind 3.4。
- PostgreSQL 16、Docker Compose、非特权 nginx。

---

## 4. 目录结构

```
backend/app/
  api/              health, system, projects, scans（审批/SSE/计划/补丁/验证/报告）
  core/ db/ models/ schemas/
  services/         scan*, approvals, remediation, events, blueprints, reports
  analyzers/        Bandit/Ruff、技术栈、工具注册表
  agents/           Agent 规范、上下文、结构化输出
  graph/            LangGraph 工作流与 checkpointer
  policies/         策略引擎
  execution/        隔离副本执行器与固定命令
  llm/              Provider 接口（OpenAI-compatible / Anthropic）
  migrations/versions/ 0001…0007
frontend/src/
  api/ hooks/ components/ pages/ layouts/ types/（Projects / Workspace / Review History）
scripts/            demo fixture、生产配置检查
docs/               ARCHITECTURE.md、DEMO.md
docker-compose.yml
.env.example
Makefile
```

---

## 5. 环境要求

Python 3.11+、Node 20+、PostgreSQL 16+、Docker 24+ / Compose v2+。
本地默认：后端 8000、前端 5173、数据库 5432（Compose 映射 55432）。

---

## 6. 环境变量

```bash
cp .env.example .env
```

| 变量 | 用途 | 默认 |
| --- | --- | --- |
| `APP_ENV` / `LOG_LEVEL` | 环境/日志 | development / INFO |
| `DATABASE_URL` | 异步连接串 | 必须 `postgresql+asyncpg://` |
| `PROJECT_STORAGE_ROOT` | 原始项目 | `var/projects`；Compose `/data/projects` |
| `WORKSPACE_ROOT` | 隔离副本 | `var/workspaces`；Compose `/data/workspaces` |
| `UPLOAD_*` | 导入/解压限额 | 50 MB / 200 MB / 5000 条 |
| `SCAN_*` | 扫描超时/结果上限/worker | 见 `.env.example` |
| `LLM_PROVIDER` | openai/deepseek/anthropic | 空 = AI 禁用 |
| `LLM_MODEL` / `LLM_API_KEY` | 模型/密钥 | 空；Key 使用 SecretStr |
| `LLM_BASE_URL` / `LLM_TIMEOUT_SECONDS` / `LLM_MAX_TOKENS` | 模型端点与限制 | 官方端点 / 90 / 2000 |
| `AGENT_MAX_FINDINGS` / `AGENT_MAX_CONTEXT_CHARS` | Agent 上限 | 10 / 20000 |
| `REPORT_MAX_FINDINGS` | 报告明细/差异上限 | 300 |
| `WORKSPACE_CLEANUP_ENABLED` | 启动清理旧工作副本 | true |
| `WORKSPACE_RETENTION_HOURS` | 工作副本保留小时 | 168 |
| `DOCS_ENABLED` | 生产是否暴露 `/docs` | 生产默认 false |
| `AUTH_SECRET_KEY` | JWT HS256 密钥 | 开发占位值；生产必须至少 32 字符且非默认 |
| `AUTH_ISSUER` / `AUTH_AUDIENCE` | JWT iss/aud | `shipshape-ai` / `shipshape-ai-web` |
| `AUTH_ACCESS_TOKEN_MINUTES` | access token 有效期 | 60 |
| `APPROVAL_EXPIRY_MINUTES` | 审批有效期 | 60 |
| `EXECUTOR_TIMEOUT_SECONDS` | 单命令超时 | 120 |
| `EXECUTOR_MAX_OUTPUT_CHARS` | 输出截断 | 20000 |
| `EXECUTOR_MEMORY_LIMIT_MB` / `EXECUTOR_CPU_SECONDS` | 资源限制 | 512 / 120 |
| `TEST_DATABASE_URL` | 测试库 | `...shipshape_test` |

---

## 7. 本地启动

```bash
# PostgreSQL 可用后
cd backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/alembic upgrade head

# 创建首个账号；--claim-unowned 仅用于旧数据迁移，不要给普通注册用户使用
SHIPSHAPE_PASSWORD='change-me-strong-password' \
  .venv/bin/python ../scripts/create_user.py \
  --email owner@example.com --claim-unowned

.venv/bin/uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev
```

打开 `http://127.0.0.1:5173/login` 登录。扫描 → 待审批 → 批准 → 恢复：

```bash
# 登录并保存 HttpOnly cookie
curl -c /tmp/shipshape-cookies \
  -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"owner@example.com","password":"change-me-strong-password"}'

curl -b /tmp/shipshape-cookies -X POST \
  http://127.0.0.1:8000/api/v1/projects/<id>/scans
curl -b /tmp/shipshape-cookies \
  http://127.0.0.1:8000/api/v1/scans/<scan-id>/approvals
curl -b /tmp/shipshape-cookies -X POST \
  http://127.0.0.1:8000/api/v1/approvals/<approval-id>/decision \
  -H 'Content-Type: application/json' \
  -d '{"decision":"approved"}'
curl -b /tmp/shipshape-cookies -X POST \
  http://127.0.0.1:8000/api/v1/scans/<scan-id>/resume
curl -b /tmp/shipshape-cookies \
  http://127.0.0.1:8000/api/v1/scans/<scan-id>/verification
```

所有业务接口要求登录；跨用户资源返回 404。`AUTH_SECRET_KEY` 在生产环境必须替换，否则应用拒绝启动。

---

## 8. Compose

```bash
cp .env.example .env
chmod 600 .env
docker compose up -d --build
docker compose ps

# 创建首个账号（项目没有公开注册接口）
docker compose exec backend python -m app.cli create-user \
  --email owner@example.com --claim-unowned
```

浏览器打开 `http://localhost:8080/login`。也可以使用：

```bash
make up
SHIPSHAPE_PASSWORD='ChangeMe-123456' \
  make user EMAIL=owner@example.com
```

- 后端入口先迁移再启动 worker；`project-data` 与 `workspace-data` 命名卷。
- 非 root；`/data/projects`、`/data/workspaces` 在镜像内预建并授权。
- nginx 反代 API/SSE，`proxy_buffering off`。
- `.env`、API Key、数据库卷和上传项目不会随 Git 上传。

端口冲突：`BACKEND_PORT=18000 FRONTEND_PORT=18080 POSTGRES_PORT=15532 docker compose up -d`。
当前为单 worker/单副本假设。

---

## 9. 数据库迁移

```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/alembic current      # 0008_chat (head)
```

- `0004`：Agent 运行、计划、SSE、AI 状态、`workflow_thread_id`。
- `0005`：审批、补丁、验证、审计；扫描状态新增 `waiting_for_approval`/`blocked`。
- `0006`：`architecture_blueprints`（版本、JSON 蓝图、生成器、时间）。
- `0007`：`users`、`auth_sessions`、`security_audit_events`、`projects.owner_id`；旧项目 `owner_id` 为 NULL，需显式 claim。
- `0008`：`chat_threads`、`chat_messages`；对话按 `project_id + scan_id + user_id` 隔离，非流式回答由现有 LLM Provider 生成。
- LangGraph checkpoint 表由 `AsyncPostgresSaver.setup()` 创建，不属于业务迁移。

---

## 10. 审批与策略

- **L0** 只读；**L1** 低副作用；**L2** 必须审批；**L3** 禁止。
- 对所有结构化补丁要求 L2；无安全补丁的动作标记 `manual`，不会执行。
- 策略拒绝：路径越界、绝对路径、凭据/私钥、`.git` 内部文件、非法行范围。
- `action_hash` 绑定 scan/plan/version/action index/finding/patch；补丁或计划变化旧审批失效。
- 审批过期、重复决定、待审批恢复、重复恢复均返回 409。
- 拒绝/过期不会执行任何补丁。

---

## 11. 隔离执行与验证

- 只复制原始项目到 `WORKSPACE_ROOT/<scan-id>/repo`；原始项目只读不变。
- 只支持结构化补丁（当前：删除单行未使用导入），校验原始 SHA-256 与路径。
- 固定命令：`python -m compileall -q .`；若存在测试则 `python -m pytest -q --disable-warnings --maxfail=1`。
- 最小环境变量、CPU/内存/文件大小/PID 限制、超时杀进程组；不传 API Key/数据库凭据。
- 复扫修改文件；只有命令通过且目标规则消失，Finding 才标记 `fixed`，补丁才 `verified`。
- 失败保留 PatchRecord/VerificationResult 与失败状态，不伪装成功。
- **限制**：文件副本 + 固定命令不是完整容器沙箱；出站网络未强制禁用；仅支持 Python pytest/compileall；不自动安装依赖。真实部署仍需独立执行服务/容器隔离。

---

## 12. 架构蓝图与审查报告

- `GET /api/v1/scans/{id}/blueprint`：获取最新蓝图，不存在时生成 v1。
- `POST /api/v1/scans/{id}/blueprint`：生成新版本。
- `GET /api/v1/scans/{id}/report`：完整报告 JSON。
- `GET /api/v1/scans/{id}/report.md`：Markdown 附件。
- `GET /api/v1/scans/{id}/report.json`：JSON 附件。

蓝图由规则生成（`deterministic_rules`），基于技术栈、发现、计划与验证状态；不调用模型，不虚构成本/负载数据。报告中的“不再出现”不等于已验证修复，只有 `fixed` + 验证通过才视为已修复。

---

## 13. 生产化与恢复

- 生产模式（`APP_ENV=production`）默认不暴露 `/docs`、`/openapi.json`。
- 启动即校验：拒绝 `CORS_ORIGINS` 通配符与默认 `shipshape:shipshape` 数据库密码；配置错误会 fail-fast。
- 所有响应增加安全头；跨域默认关闭凭据。
- 账号认证使用 scrypt 密码哈希 + 可撤销 JWT 会话；审批人来自服务端身份。
- 单账号/项目所有权隔离不等同多租户 RBAC；生产环境仍不得默认公网暴露。
- 启动清理 `WORKSPACE_ROOT` 中超过 `WORKSPACE_RETENTION_HOURS` 的副本；只删除目录，不删除数据库补丁/验证记录，且跳过符号链接。
- 待审批扫描依赖 DB 审批记录 + LangGraph checkpoint；运行中进程重启由 worker 重新入队。
- 配置检查：

```bash
cd backend
APP_ENV=production \
DATABASE_URL='postgresql+asyncpg://user:strong@db:5432/shipshape' \
CORS_ORIGINS='https://your-host.example' \
.venv/bin/python ../scripts/check_production.py
```

- 完整演示步骤见 [`docs/DEMO.md`](docs/DEMO.md)；生成 fixture：`make demo-zip`。

---

## 14. SSE 事件

`GET /api/v1/scans/{id}/events`：持久化事件、`Last-Event-ID` 重放、终态关闭；前端 EventSource + 轮询回退。
事件含 `scan.created`、`stage_started/completed`、`finding_created`、`approval_required`、`patch_applied`、`verification_completed`、`completed/blocked/failed`。

---

## 15. API 摘要

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/auth/login` | 登录，设置 HttpOnly JWT Cookie |
| GET | `/api/v1/auth/me` | 当前登录用户 |
| POST | `/api/v1/auth/logout` | 撤销服务端会话并清除 Cookie |
| GET/POST | `/api/v1/projects/{id}/chat` | 项目/扫描范围 AI 对话（持久化、非流式） |
| GET | `/api/v1/scans?project_id=&status=` | 历史扫描过滤 |
| GET | `/api/v1/scans/{id}/diff?against_scan_id=` | 同项目扫描版本对比 |
| POST | `/api/v1/projects/{id}/scans` | 创建/复用扫描（需登录且为项目 owner） |
| GET | `/api/v1/scans/{id}` | 状态、Agent、计划、审批、补丁、验证 |
| GET | `/api/v1/scans/{id}/events` | SSE |
| GET/POST | `/api/v1/scans/{id}/remediation-plan` | 计划 |
| GET | `/api/v1/scans/{id}/approvals` | 扫描审批 |
| GET | `/api/v1/approvals?status=pending` | 全局审批 |
| POST | `/api/v1/approvals/{id}/decision` | 批准/拒绝 |
| POST | `/api/v1/scans/{id}/resume` | 恢复工作流 |
| GET | `/api/v1/scans/{id}/patches` / `verification` | 补丁/验证记录 |
| GET | `/api/v1/scans/{id}/sbom` | 依赖清单 CycloneDX SBOM |
| GET/POST | `/api/v1/scans/{id}/blueprint` | 获取/生成架构蓝图 |
| GET | `/api/v1/scans/{id}/report` | 审查报告 JSON |
| GET | `/api/v1/scans/{id}/report.md` / `report.json` | 报告附件导出 |
| GET | `/health/live` / `ready` | 健康检查 |

所有项目、扫描、Finding、报告、审批与恢复接口都要求登录并按项目所有权校验；无权资源统一 404。新账号通过 `scripts/create_user.py` 创建。

---

## 16. 测试

```bash
cd backend
.venv/bin/ruff check .
.venv/bin/pytest -q
cd ../frontend && npm run build
```

覆盖：ZIP 攻击面、技术栈、确定性扫描、Agent Schema、归并、SSE、迁移、策略、审批、过期/篡改、隔离副本、真实 pytest/复扫、命令注入、路径穿越、拒绝/幂等恢复、报告导出、生产配置、工作区清理与完整 E2E。

### Phase 5–7 验收记录（2026-10-18，实际执行）

| 检查 | 结果 |
| --- | --- |
| `ruff` | `All checks passed!` |
| `pytest -q` | **128 passed**（3 个 SQLAlchemy 连接回收 warning，无失败） |
| `alembic current` | `0008_chat (head)` |
| 真实 F401 扫描 | 202 → `waiting_for_approval`；1 个待审批补丁；原始文件未变、无工作副本 |
| 批准 + 恢复 | completed；补丁 `applied/verified`；compileall、pytest、Ruff 复扫全部 passed；F401 标记 fixed |
| 隔离性 | `var/projects/<id>/original/app.py` 保留 `import os`；`var/workspaces/<scan>/repo/app.py` 已删除该行 |
| 拒绝 | 扫描 blocked；无补丁、无工作副本；原始项目不变；重复恢复 409 |
| 过期/篡改 | 审批过期与 action_hash 篡改均 409，不执行 |
| 路径穿越 | 策略判定 L3，无审批、无执行 |
| 命令注入 | 固定 argv 不解释 shell 元字符（测试） |
| SSE | 含 `approval_required`、`patch_applied`、`verification_completed`、`completed` |
| 前端 | build 成功；Playwright 渲染审批中心与待审批扫描页 |
| Compose | 三服务 healthy；经 nginx 用 `docs/DEMO.md` fixture 完成上传→待审批→批准→恢复→报告；patch/compileall/pytest/Ruff 全通过；安全头单份；`0007`；非 root |
| 工作区卷 | `/data/workspaces/<scan>/repo` 权限正确，原始 `/data/projects` 不变 |
| 架构蓝图 | 9 项条件性中间件建议，含状态/条件/成本/替代方案；非全部 recommended；实施顺序与验收标准 |
| 报告 API | JSON 报告包含范围、发现、审批、补丁、验证、剩余风险、未验证项、蓝图、diff |
| 报告导出 | Markdown/JSON 附件下载；Markdown 含风险、差异、蓝图、能力限制 |
| 工作台前端 | `/projects`、`/projects/:id`、`/history` 真实渲染；Finding 选择、AI 对话与旧路由重定向已冒烟 |
| 差异 | 单测覆盖新增/已验证修复/仍开放/不再出现；不把“不再出现”当作修复 |
| E2E（Phase 7） | 导入→扫描→待审批→批准→补丁→pytest/复扫→报告/导出，全部通过 |
| 安全头 | health/report 响应含 nosniff、DENY、no-referrer、Permissions-Policy、CORP |
| 生产配置 | 默认隐藏 docs/OpenAPI；通配 CORS、默认 DB 密码均 fail-fast |
| 工作区清理 | 仅删除超期目录，保留近期目录与符号链接 |
| 演示 | `scripts/make_demo_zip.py` 生成 4 文件 fixture；`docs/DEMO.md` 完整流程 |
| 依赖审计 | `npm audit --omit=dev`：0 漏洞；dev-only 构建链仍有 9 项（Tailwind/PostCSS，修复需 Tailwind 4 破坏性升级） |

> 本环境无真实 LLM Key；AI 路径以 fake provider 测试验证，真实运行显示 AI skipped。自动补丁仅 F401，未对真实业务项目批量修改。蓝图由确定性规则生成，未调用模型。2 个 SQLAlchemy 连接回收 warning 已记录，测试无失败。

---

## 17. 常见问题

**1. 扫描停在 waiting_for_approval？** 到审批中心批准/拒绝，再在扫描页点“恢复工作流”。系统不会自动执行。

**2. 批准按钮后为什么没执行？** 决策与执行分离；必须调用 `/resume`。恢复前会再次校验审批、过期、计划版本与动作哈希。

**3. 恢复 409？** 待审批、状态已变化、重复恢复或审批过期/动作篡改，均会拒绝。

**4. 补丁在哪里？** 只写入 `WORKSPACE_ROOT/<scan>/repo`；原始项目不变。

**5. 为什么只有 F401 可自动修复？** 目前仅实现了可安全校验的单行未使用导入删除；其他问题只生成人工建议。不要期待通用自动修复。

**6. 执行器是容器沙箱吗？** 不是。它是文件副本 + 固定命令 + 资源限制；未强制禁用网络。生产需要独立隔离执行服务。

**7. 测试 warning？** 当前审批/E2E 集成测试会产生 2 个 SQLAlchemy 连接 GC warning，不影响断言与功能；已记录为待清理项。

**8. 报告在哪里？** 导航“审查报告”或扫描详情右上角“审查报告”；支持 Markdown/JSON 下载。蓝图不是强制引入中间件清单，请阅读每项条件与替代方案。

**9. 为什么“不再出现”不算修复？** 工具失败、规则变化或文件未覆盖都可能让发现消失；只有补丁验证通过且 Finding 标记 fixed 才算已验证修复。

---

## 18. 安全边界与限制

- 已实现账号认证与项目所有权，但没有多租户/RBAC；单个账号被攻破仍可访问其全部项目。
- 静态扫描、AI 与执行器均不提供安全保证；0 findings 不代表安全。
- 自动补丁范围窄，可能误删有副作用的导入；因此仍需人工审批与测试。
- 文件副本隔离不等于容器/内核隔离；执行测试会运行项目代码，必须在可信环境并接受风险。
- 出站网络未强制禁用；依赖安装不自动执行；JS 测试不运行。
- 单 worker/单副本；checkpoint 与业务审批表分离。
- 架构蓝图基于静态画像与扫描结果，未做容量/成本实测；中间件建议必须结合业务判断。
- 报告是审查记录，不是安全认证或上线许可；“不再出现”不等于已验证修复。
- P0 已完成认证、项目所有权、审批身份绑定与安全审计；仍无多租户/RBAC、容器沙箱、自动化浏览器 E2E 套件与审计保留策略。

---

## 19. CNB / 生产注意事项

1. 使用 Compose 与命名卷；容器端口可能需平台转发。
2. 多副本前拆分 worker；审批恢复依赖持久化 checkpoint + 业务表。
3. 生产需真实认证/授权、独立执行器（无 Docker Socket、非特权、只读根、网络禁用、资源限制）、密钥管理、审计保留。
4. 不得通过关闭隔离或挂载宿主敏感目录绕过限制。

---

## 20. MVP 后续建议

1. 多租户/RBAC：组织、成员、角色矩阵、审批人权限与审计签名。
2. 独立执行器：容器/微虚拟机、只读根、网络禁用、依赖安装白名单。
3. 依赖数据源扩展：接入完整 OSV 数据库、pip-audit/npm audit 与许可证库，并维护离线缓存更新策略。
4. 自动化浏览器 E2E：Playwright 套件覆盖项目导入、审批、恢复与报告下载。
5. 审计保留与告警：事件保留策略、异常审批告警、报告归档。
6. 不得用本报告宣称“绝对安全”或“可无条件上线”。

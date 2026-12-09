# ShipShape AI — Phase 7 架构说明

本文只描述当前真实实现；MVP 范围已收尾，但认证、容器沙箱等生产级能力仍需后续补强。

## 1. 范围

- 确定性扫描 → 多 Agent 审查 → 修复计划 → 策略门 → 人工审批 → 隔离副本执行 → 测试/复扫 → 审计 → 蓝图/报告。
- 未配置模型时 Agent 为 skipped；未批准时补丁不执行；原始项目永不被修改。
- 执行器是文件副本 + 固定命令 + 资源限制，不是完整容器沙箱。
- 蓝图由确定性规则生成，报告实时聚合；二者都不构成安全认证。

## 2. 拓扑

```
React
  ├── REST + SSE
  ▼
FastAPI
  ├── scans / approvals / plans / patches / verification APIs
  ├── ScanWorker（DB 队列，单进程）
  ├── WorkflowService（LangGraph + AsyncPostgresSaver）
  │     plan → policy_gate → interrupt → resume → execute_approved
  ├── PolicyEngine
  ├── RestrictedExecutor
  │     workspace/<scan>/repo + compileall/pytest + Ruff rescan
  ├── BlueprintService / ReportService
  │     deterministic blueprint + diff + Markdown/JSON
  ├── Security headers + production config guards
  ├── Workspace retention cleanup
  └── ScanEventService
  ▼
PostgreSQL 业务表 + LangGraph checkpoint 表 + architecture_blueprints
```

## 3. 模块

| 路径 | 职责 |
| --- | --- |
| `app/policies/engine.py` | L0–L3 策略、路径校验、action_hash |
| `app/services/approvals.py` | 审批创建/复用、决定、过期、哈希/版本校验 |
| `app/execution/executor.py` | 工作副本、结构化补丁、命令、复扫、Patch/Verification/Audit |
| `app/execution/tooling.py` | 固定 argv 子进程、资源限制、输出脱敏 |
| `app/graph/workflow.py` | 策略门、interrupt/resume、执行节点、AI 状态 |
| `app/services/remediation.py` | 计划 + F401 安全补丁生成 |
| `app/models/scan.py` | ApprovalRequest/PatchRecord/VerificationResult/AuditEvent |
| `app/models/report.py` | ArchitectureBlueprint 持久化 |
| `app/services/blueprints.py` | 条件性中间件、分层、步骤、验收标准 |
| `app/services/reports.py` | 报告聚合、diff、剩余/未验证项、Markdown |
| `app/schemas/report.py` | 蓝图与报告 DTO |
| `app/execution/maintenance.py` | 旧工作副本清理 |
| `app/core/middleware.py` | 请求上下文 + 安全响应头 |
| `app/api/v1/endpoints/scans.py` | 审批、恢复、补丁、验证、报告、SSE |

## 4. 数据模型（0005–0008）

新增扫描状态：`waiting_for_approval`、`blocked`。

`approval_requests`：

- scan_id、plan_id、plan_version、action_index、action_hash、action_title、action_snapshot
- requested_by、status（pending/approved/rejected/expired）、decision、decided_by、decision_at、expires_at
- 唯一 `(scan_id, action_hash)`；索引 `(scan_id,status)`、`(status,expires_at)`

`patch_records`：finding_id、action_hash、summary、patch_hash、changed_files、execution_status、verification_status。

`verification_results`：patch_id、check_type、command_name、exit_code、status、sanitized_output、时间。

`audit_events`：actor、action、target、details（脱敏）。

计划动作 JSON 增加可选 `patch`：

```json
{
  "file_path": "app.py",
  "original_sha256": "...",
  "line_start": 1,
  "line_end": 1,
  "replacement": "",
  "summary": "..."
}
```

## 5. 策略引擎

- 无 patch → `manual`，不可执行、无需审批。
- 有 patch → L2，必须审批。
- 拒绝：路径不在项目内、文件不存在、`.env`/私钥、`.git`、非法行范围 → L3，整份计划 blocked。
- `action_hash = sha256(canonical(scan_id, plan_id, plan_version, index, finding_id, patch))`。
- 策略由后端决定，LLM 无权决定权限。

## 6. 审批和 LangGraph 中断

- 策略门为可执行动作 upsert `ApprovalRequest`（幂等、绑定计划版本/哈希/过期）。
- 有 pending → 扫描 `waiting_for_approval`，发出 `scan.approval_required`，调用 `interrupt()`。
- 检查点由 `AsyncPostgresSaver` 持久化；扫描的 `workflow_thread_id` 稳定。
- 决策 API 只记录批准/拒绝；不自动执行。
- 恢复 API：
  - 要求扫描状态 waiting、无 pending（过期先标记）；
  - 原子 `waiting → running` 防重复恢复；
  - `Command(resume=...)` 恢复同一 thread；
  - 策略门重读决定：rejected → blocked；approved → 执行节点。
- 决策/恢复时重新校验审批状态、过期、计划版本、动作哈希；变化即 409。
- 拒绝后不产生补丁/工作副本。

## 7. 修复计划与补丁

- 计划按严重度生成动作（最多 20）。
- 仅对 **Ruff F401**、单行 `import`/`from ... import`、非 `__init__.py` 生成删除补丁。
- 校验：路径在项目内、文件存在、行范围合法、原始 SHA-256。
- 没有安全补丁 → manual，不进入审批执行。
- 重新生成计划会过期旧 pending 审批。

## 8. 隔离执行器

步骤：

1. 复制原始项目到 `WORKSPACE_ROOT/<scan>/repo`；删除旧副本；拒绝 symlink。
2. 按审批动作验证 action_hash/审批状态/过期。
3. 校验原始文件 SHA-256；仅在副本中替换行区间；临时文件 + `os.replace`。
4. 固定命令：
   - `python -m compileall -q .`
   - 若存在测试：`python -m pytest -q --disable-warnings --maxfail=1`
5. Ruff 复扫；目标 F401 消失才视为修复。
6. 记录 PatchRecord、VerificationResult、AuditEvent；更新 Finding `fixed` 仅当所有检查通过。
7. 失败保留失败状态，原始项目不变。

限制：

- 最小环境、CPU/内存/文件大小/PID、超时、进程组终止。
- 未使用 namespace/容器；出站网络未强制禁用；测试会执行项目代码。
- 只支持 Python compileall/pytest；不安装依赖；不运行 JS 测试。

### 4.1 0006 架构蓝图

`architecture_blueprints`：scan_id、version、title、summary、blueprint JSONB、generator、created_at。

`architecture_blueprints`：

- scan_id、version、title、summary、blueprint JSONB、generator、created_at。
- 唯一 `(scan_id, version)`；索引 `(scan_id, created_at)`。
- blueprint JSON 包含 current/target、principles、layers、middleware、steps、acceptance_criteria、risks、limitations。

### 4.2 0007 认证

- `users`：id、email（唯一）、password_hash、is_active、created_at、updated_at。
- `auth_sessions`：user_id、jti（唯一）、expires_at、revoked_at、created_at。
- `security_audit_events`：actor_id、action、target_type/target_id、result、request_id、details、created_at。
- `projects.owner_id`：可空以兼容旧数据；API 对 NULL owner 一律返回 404，需显式 claim。

### 4.3 0008 对话

- `chat_threads`：project_id、scan_id（可空）、user_id；部分唯一索引保证同一用户同一项目/扫描只有一个线程。
- `chat_messages`：thread_id、role（user/assistant）、content、context JSONB、created_at。
- 线程和消息级联删除；所有查询先过 `require_project/require_scan`。

## 9. 架构蓝图与报告

- 蓝图由规则生成，输入为 Profile、Finding 状态、计划与验证记录；不调用模型。
- 每个中间件建议包含 `status`（recommended/conditional/not_needed）、条件、成本、替代方案、证据、优先级。
- 不会把所有中间件标为推荐；Redis/队列/限流等默认条件性，除非有对应证据。
- 报告聚合 `ScanDetail`、Finding、审批、补丁、验证、蓝图与 diff；报告不持久化，实时生成。
- diff 基于规则/文件/行/标题匹配：
  - `fixed_findings` 只包含当前 `fixed` 且上一版本存在的项；
  - `no_longer_detected` 单独列出，不能视为已验证修复；
  - `new_findings`、`still_open` 与严重度 delta 同时展示。
- 剩余风险 = 开放发现 + 待审批 + 验证失败；未验证项 = skipped/failed 工具/Agent、未运行测试、失败/缺失补丁验证、人工整改、静态范围。
- Markdown/JSON 导出保留能力限制与结论边界，不输出“安全/可上线”保证。

## 10. API

| 方法 | 路径 |
| --- | --- |
| POST | `/auth/login` |
| GET | `/auth/me` |
| POST | `/auth/logout` |
| GET | `/scans/{id}/approvals` |
| GET | `/approvals?status=` |
| POST | `/approvals/{id}/decision` |
| POST | `/scans/{id}/resume` |
| GET | `/scans/{id}/patches` |
| GET | `/scans/{id}/verification` |
| GET/POST | `/scans/{id}/remediation-plan` |
| GET/POST | `/scans/{id}/blueprint` |
| GET/POST | `/projects/{id}/chat` |
| GET | `/scans?project_id=&status=` |
| GET | `/scans/{id}/diff?against_scan_id=` |
| GET | `/scans/{id}/report` |
| GET | `/scans/{id}/report.md` / `report.json` |

`ScanDetail` 返回 approvals/patches/verification。

## 11. 前端

- 三个主要区域：`/projects`（项目入口）、`/projects/:id`（Workspace）、`/history`（Review History）。
- `/login` 登录页；`RequireAuth` 保护工作台；`/status` 保留诊断页。
- Workspace 桌面为 38% AssistantPanel + 62% ReviewPanel；小屏切换助手/审查面板。
- 左侧对话绑定 `project_id + scan_id`，持久化到 `chat_threads/chat_messages`；当前为非流式真实模型回答，无 Key 时明确 503。
- 右侧 ReviewPanel 内部使用概览/问题/修复/架构/报告标签，不新增独立顶层页面。
- Finding 选中态写入 URL（`scan`、`finding`、`tab`）；点击右侧 Finding 可把上下文带入左侧对话。
- 审批、恢复、重跑和补丁/验证均复用既有 API；服务端权限不因 UI 重构而改变。
- Review History 使用真实 Scan 分页数据与实时 Report；同项目版本对比走 `/scans/{id}/diff`。
- 报告不持久化为冻结快照；“不再出现”不等于已验证修复；代码级 unified diff 仍未支持。
- 旧 `/scans`、`/scans/:id`、`/approvals`、`/reports` 保留重定向。

## 12. 测试

- 策略路径/哈希；审批过期、篡改；拒绝/待审批恢复；重复恢复。
- F401 计划补丁；真实隔离副本；原始文件不变；compileall/pytest/Ruff 复扫；Finding fixed。
- 命令注入（固定 argv）、路径穿越。
- SSE approval/patch/verification。
- 蓝图条件/成本/替代方案；报告 JSON/Markdown；diff 的单测；迁移 0006。
- Chat 认证/越权/跨项目扫描/持久化/无 Key/模型失败；历史过滤与同项目双扫描对比；迁移 0008。
- Compose 真实审批/执行；前端构建与 Playwright。
- Phase 7：完整后端 E2E、安全头、生产配置 fail-fast、工作区清理、演示 fixture。
- P0：未认证 401、跨用户 404、审批身份/计划失效/令牌过期/注销测试。

## 13. 生产化加固与恢复

### 13.1 P0 认证与授权

- `users`：scrypt 密码哈希、邮箱唯一、active 标记。
- `auth_sessions`：JWT `jti` 服务端撤销记录；过期/注销后立即失效。
- JWT HS256：校验 `exp/iat/iss/aud/jti/type`；生产强制非默认、至少 32 字符密钥。
- Cookie：HttpOnly、SameSite=Lax；生产 `Secure`；同时支持 Bearer 供 CLI/API 客户端。
- `security_audit_events`：登录失败、鉴权拒绝、审批、恢复；包含 actor_id、action、target、result、request_id。
- `projects.owner_id`：新项目必须绑定登录用户；旧项目 NULL 不可读，需用 `scripts/create_user.py --claim-unowned` 显式迁移。
- 所有项目/扫描/Finding/报告/审批/恢复接口都通过 `require_project` / `require_scan` / `require_approval`；跨用户资源返回 404。
- 审批人来自服务端 `User`；客户端 `decided_by` 已从输入 Schema 删除。
- `/login` 为受保护页面之外的路由；前端 AuthProvider 通过 `/auth/me` 恢复登录态，401 时清理状态。

- `SecurityHeadersMiddleware` 为所有响应添加 nosniff、DENY、no-referrer、Permissions-Policy、CORP。
- 生产模式默认关闭 `/docs` 与 `/openapi.json`（`DOCS_ENABLED` 可显式覆盖）。
- Settings 启动校验：生产禁用 `CORS_ORIGINS=*` 与默认 `shipshape:shipshape` 数据库密码。
- 启动输出单用户审批/无认证警告，不把“配置通过”等同于可公网部署。
- 启动清理 `WORKSPACE_ROOT` 下超过 `WORKSPACE_RETENTION_HOURS` 的目录；跳过符号链接，保留数据库补丁/验证记录。
- 待审批依赖审批表 + checkpoint；运行中崩溃重启后 worker 将 `running` 重新入队。
- `scripts/check_production.py` 只打印非敏感配置摘要；`docs/DEMO.md` 提供可重复演示。

## 14. 已知限制

1. 单用户审批，无真实身份/权限系统；不得公网暴露。
2. 自动补丁仅 F401；可能误删有副作用的导入，需审批/测试。
3. 文件副本不是完整沙箱；网络未强制禁用；依赖未安装。
4. 验证仅 compileall/pytest/Ruff；不覆盖运行时/部署。
5. 计划重新生成会使旧审批失效，需重新审批。
6. `blocked`/验证失败不会自动回滚（原始从未被修改；副本保留供审计）。
7. 单 worker/单副本；checkpoint 与业务表职责分离。
8. 测试存在 2 个 SQLAlchemy 连接回收 warning，待清理。
9. 蓝图不含容量/成本实测；中间件建议必须结合业务条件，不能当作强制清单。
10. 报告不持久化，按当前 DB 记录实时生成；“不再出现”不等于已验证修复。
11. 报告/导出未做 HTML 渲染，Markdown 注入面较小但内容仍需按纯文本处理。

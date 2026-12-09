# ShipShape AI：三分钟 MVP 演示

演示主线：**上传项目 → 定位问题 → 审批修复 → 测试/复扫 → 下载补丁与报告**。
无 LLM Key 也可走确定性流程；Agent 会如实显示 skipped，不模拟真实模型输出。

## 启动与彩排

需要 Docker Engine / Desktop 和 Docker Compose v2。Windows 可在 WSL 或 Git Bash 执行：

```bash
bash scripts/start_demo.sh
```

脚本首次复制 `.env.example` 为 `.env`，构建三服务、等待健康检查并创建账号。
交互输入密码；自动化环境可预先设置 `SHIPSHAPE_PASSWORD` 和 `DEMO_EMAIL`。
已有账号不会重置密码，不会自动认领其他账号或旧数据。
端口冲突可先设置 `FRONTEND_PORT`、`BACKEND_PORT`、`POSTGRES_PORT`。

生成示例（本机 Python 3）：

```bash
python scripts/make_demo_zip.py -o /tmp/shipshape-demo.zip
```

没有本机 Python 时，可在 CNB 开发环境生成，再下载 ZIP 到浏览器所在电脑。
示例含一个 Ruff F401 未使用导入和真实 pytest 测试。先登录，再上传。
首次镜像构建和拉取依赖提前完成，不占路演三分钟；彩排一次完整流程。

## 三分钟台词与操作

| 时间 | 画面 / 操作 | 可以直接说的台词 |
| --- | --- | --- |
| 0:00–0:25 | 项目库 | AI 能很快生成代码，但“能跑”不等于工程质量合格。ShipShape AI 把扫描、审批和验证串起来，让开发者拿到可检查的修复结果。 |
| 0:25–0:55 | 上传 ZIP，点击开始扫描 | 这里导入一个包含未使用导入的 Python 项目。系统识别技术栈，用 Bandit 和 Ruff 给出可追溯的规则结果。配置模型后还可以加入多 Agent 审查。 |
| 0:55–1:25 | 工作台，问题与修复计划 | 问题有文件、行号和来源。当前自动补丁只覆盖可校验的 F401 单行导入；其他问题给人工建议。原始项目保持不变。 |
| 1:25–1:55 | “修复”标签内批准、恢复 | 每个补丁都要我批准，审批与具体动作绑定。批准后再显式恢复工作流，系统才在隔离副本上执行。 |
| 1:55–2:25 | 补丁与验证 | 这里显示真实 compileall、pytest 和 Ruff 复扫结果。验证失败会留下失败记录，不会显示已修复。 |
| 2:25–2:50 | 工作台“报告”标签，下载补丁、SARIF | 新增交付出口：下载的补丁可以先用 git apply --check 检查，再应用到自己的分支。SARIF 可以交给支持标准格式的代码审查工具。 |
| 2:50–3:00 | 报告 / 分支提交记录 | 我们用 Git 分支和多次提交管理迭代，并用 Docker Compose 启动完整系统。它完成了审查到修复交付的 MVP 闭环。 |

最后一句中 PR 和 CodeBuddy 的使用情况，只展示你真实完成的记录，不能把指引当使用证明。

## 功能验收

1. 登录后上传 ZIP，进入项目并开始扫描。
2. 待审批前无修复工作副本，`fix.patch` 下载返回 409。
3. 工作台“修复”标签内批准，再点击“恢复工作流”。
4. 查看补丁 verified、compileall/pytest/Ruff passed。
5. 进入工作台“报告”标签，点击“下载修复补丁”。在同版本项目根目录执行：

   ```bash
   git apply --check /path/to/downloaded.patch
   git apply /path/to/downloaded.patch
   git diff
   ```

6. 下载 Markdown、JSON、SARIF，确认报告来源、剩余风险与限制。
7. 额外彩排一次拒绝审批：扫描 blocked，不能下载修复补丁。

## API 调试

所有业务接口需要登录 Cookie 或 Bearer Token。先登录，后续 curl 均带 Cookie：

```bash
# 将示例密码改为自己创建的密码；不要把真实密码或 Cookie 提交到 Git。
curl -c /tmp/shipshape-cookies -X POST http://localhost:8080/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"owner@example.com","password":"your-local-demo-password"}'

curl -b /tmp/shipshape-cookies -X POST http://localhost:8080/api/v1/projects \
  -F 'name=Demo Project' -F 'archive=@/tmp/shipshape-demo.zip;type=application/zip'
# 创建扫描、审批 / 恢复接口见 README；审批身份由服务端登录账号确定。
curl -b /tmp/shipshape-cookies -OJ http://localhost:8080/api/v1/scans/<scan-id>/report.sarif
curl -b /tmp/shipshape-cookies -OJ http://localhost:8080/api/v1/scans/<scan-id>/fix.patch
```

## 本地开发（不使用 Docker）

先准备 PostgreSQL 16+，复制并配置 `.env`：

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/alembic upgrade head
.venv/bin/alembic current  # 0008_chat (head)
.venv/bin/python -m app.cli create-user --email owner@example.com
.venv/bin/uvicorn app.main:app --reload --port 8000
# 另一个终端
cd frontend
npm ci
npm run dev
```

本地开发登录地址 `http://127.0.0.1:5173/login`。生产配置检查见 README。

## 恢复与限制

待审批记录与 checkpoint 持久化；审批后需显式恢复。工作副本默认保留 168 小时。
停止使用 `docker compose down`；不要添加 `-v`，以免删除数据卷。

当前自动修复只有 F401，执行器是副本 + 资源限制，未提供完整容器沙箱和网络隔离。
报告是审查记录；测试通过与零发现都不等于安全认证。

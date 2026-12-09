# 本次交付的实际验证

已基于主分支 `5c61910` 重放提交并适配新版 Workspace 报告标签。
以下结果来自本次 `feat/mvp-delivery` 开发环境，仅描述实际运行的检查。
原 README 的 Phase 5–7 验收表是上游仓库记录，不是本次重新执行的容器验收。

| 检查 | 本次结果 |
| --- | --- |
| 后端 `ruff check .` | 通过 |
| 后端 `python -m compileall -q app` | 通过 |
| 后端 `pytest -q` | **89 passed, 60 skipped** |
| 新增导出测试 | **21 passed**；包含 9 组真实 `git apply` 测试，以及源文件篡改、符号链接、重叠范围、路径与 SARIF 来源状态测试 |
| SARIF 官方 Schema 校验 | 空结果和含中文路径的结果均通过 Microsoft 仓库 SARIF 2.1.0 JSON Schema 校验；校验工具仅用于开发环境，不增加产品运行依赖 |
| 前端 `npm ci` / `npm run build` | 通过，包含 TypeScript 检查与 Vite 构建 |
| `bash -n scripts/start_demo.sh` | 通过；不是 Docker 运行验收 |
| 演示 ZIP 生成 | `scripts/make_demo_zip.py` 成功 |
| Git diff 空白检查 | `git diff --check` 通过 |
| Git 分支与提交 | 已在 `feat/mvp-delivery` 分阶段提交后端、前端与演示交付内容 |
| 远程推送 | 未成功：CNB Git 需要用户名凭据，当前环境没有写入认证；未创建远程 PR |

## 尚需在你的运行环境完成

- 60 个测试因没有可用 PostgreSQL 被跳过。其中包含登录、对象授权、审批、迁移与完整端到端测试。
  已扩展 E2E 用例覆盖导出状态、跨账号/匿名访问、工作副本被写入后仍只导出审批内容、原始文件摘要变化后的拒绝行为，但本次未执行这些数据库用例。
- 当前环境没有 Docker Engine，未构建或运行 Compose 镜像，启动脚本只做了语法检查。
- 未接入真实 LLM Key，也未实际调用 CodeBuddy；CODEBUDDY_WORKFLOW.md 是后续实操指引。
- 未运行 reviewdog 二进制或 GitHub Code Scanning；通过 SARIF Schema 不等于所有消费者兼容性已验证。

建议在有 PostgreSQL 与 Docker 的 CNB / 本机环境执行：

```bash
bash scripts/start_demo.sh
# 在本机 backend Python 环境中，指向专用测试库，不要使用生产库
cd backend
TEST_DATABASE_URL='postgresql+asyncpg://shipshape:shipshape@127.0.0.1:55432/shipshape_test' \
  .venv/bin/pytest -q
```

Compose 初始数据库脚本会在首次创建数据卷时建立 `shipshape_test`。
已有数据卷若未包含此库，请先创建专用测试库，避免误连业务数据库。

# 本次增强的开源参考与取舍

已适配主分支 5c61910（Workspace UI / 0008_chat），继续使用 FastAPI + React + LangGraph + Bandit/Ruff。
这次增强围绕“审查 → 审批 → 验证 → 带走修复结果”，没有替换 Agent 框架。

| 项目 / 官方资料 | 采用方式 | 没有引入的部分 |
| --- | --- | --- |
| [reviewdog/reviewdog](https://github.com/reviewdog/reviewdog)（MIT） | 参考其 SARIF 2.1.0 输入约定，输出相对源文件 URI、规则与行号；后续可作为现成消费者 | 不引入 Go 服务或 GitHub Token；不在平台中自动发表 PR 评论 |
| [microsoft/sarif-python-om](https://github.com/microsoft/sarif-python-om)（MIT） | 使用公开 SARIF 2.1.0 JSON Schema 验证自有适配器 | 不增加整套对象模型运行依赖 |
| [astral-sh/ruff](https://github.com/astral-sh/ruff)（MIT） | 保留已有规则扫描和 F401 补丁范围 | 不开放任意规则自动修复，不扩大无人审批执行权限 |
| [microsoft/bandit-sarif-formatter](https://github.com/microsoft/bandit-sarif-formatter) | 调研后未采用：已归档，且只适配 Bandit；本项目还需要 Ruff/Agent 统一结果 | 未复制或安装该项目 |

没有直接复制上述项目源码。新增模块为本项目自行实现的格式适配与补丁重建，因此没有新增运行依赖。
如果后续复制上游源码，应保留对应版权和许可证文本，并锁定来源版本。

## 新接口

- `GET /api/v1/scans/{id}/report.sarif`：完整发现集，不受 `REPORT_MAX_FINDINGS` 人类报告截断限制。
  保留工具命名空间、严重性、AI/规则证据来源、发现状态和分析器执行状态。
  路径不合法时不输出物理位置；不会输出宿主绝对路径或把 URL 当源文件。
  扫描未完成或分析器存在失败、部分完成、跳过时，`executionSuccessful=false`。
  原上传项目的发现即使在工作副本已修复仍保留，并以 `properties.status` 标记。
- `GET /api/v1/scans/{id}/fix.patch`：全部补丁执行成功且验证通过后，导出审批绑定的 Git unified diff。
  按原始文件与审批动作重建，不读取或打包测试工作副本；过期清理工作副本后仍能导出。
  已执行审批的有效期结束不影响历史结果下载；计划被篡改、原始摘要变化、符号链接、重叠补丁会拒绝。
  单个源文件最大 2 MiB，仅支持 UTF-8 文本；没有可验证修复、未完成或验证失败时返回 409。
  两个接口均沿用登录与项目所有权校验，跨用户资源返回 404，下载响应不缓存。

## 使用输出

在与上传版本一致、已自行保存改动的本地项目中：

```bash
git apply --check /path/to/shipshape-scan.patch
git apply /path/to/shipshape-scan.patch
git diff
# 运行项目自己的测试，再按正常分支 / PR 流程交付
```

可选：本机已安装 reviewdog 后，在被扫描项目的根目录解析报告：

```bash
reviewdog -f=sarif -reporter=rdjson -filter-mode=nofilter < /path/to/report.sarif
```

本次实现不等同自动接入 GitHub Code Scanning；消费者的账户权限和 CI 配置仍需单独设置。

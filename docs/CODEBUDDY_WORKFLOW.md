# 用 CodeBuddy 完成一次真实开发迭代

本次代码由当前助手完成。此文是你在 CodeBuddy 中执行的步骤，**不是已经使用 CodeBuddy 的证明**。
请在 CNB 开发环境或本地 CodeBuddy 中完成一次真实的小改动，保留截图与提交。

## 对应活动要求

| 要求 | 可交付材料 |
| --- | --- |
| 可运行、可演示 MVP | 按 DEMO.md 完整走一次上传、审批、验证、下载 |
| Git 分支 + 多次提交 | `git log --oneline main..feat/mvp-delivery`，再补自己的 CodeBuddy 提交 |
| 最终 PR | 把功能分支推到有写权限的 CNB 仓库，向 main 创建 PR；描述参考 PR_DESCRIPTION.md |
| CodeBuddy Chat | 让它解释现有补丁导出的信任边界，并保存对话截图 |
| CodeBuddy Inline Chat | 选中报告页的补丁下载按钮，改善禁用时的提示文案，保存前后差异 |
| CodeBuddy Agent | 让它围绕这次实际修改运行相关检查、修正问题并提交；保存执行记录 |
| Docker 加分 | 执行启动脚本、截图 `docker compose ps` 与健康状态 |
| 3 分钟 Demo | 使用 DEMO.md 时间表彩排，展示真实功能 |

这是对现有仓库的增强；不要在提交材料中声称整个系统是在本次四小时内从零完成。

## 可直接输入的提示词

Chat：

> 阅读 backend/app/services/patch_export.py 和下载接口，解释为什么不能直接把测试工作副本打包发给用户。请指出实际的校验和限制，不要扩展架构。

Inline Chat：选中 `frontend/src/components/ReviewPanel.tsx` 中“下载修复补丁”按钮：

> 改善这里禁用状态的说明。待审批时提示“审批并恢复后可下载”，没有修复时提示“本次扫描没有已验证补丁”，失败时提示“请先处理验证失败”。只修改相关文案和可访问性，不增加依赖或更改下载条件。

Agent：

> 在现有功能分支完成上述提示文案改动，保持后端授权和审批逻辑不变。运行 frontend 的 npm run build，检查 git diff，提交一次具体、可审阅的改动。报告实际结果，不要声称未运行的检查已通过。

## 实际记录（完成后填写）

| 时间 | CodeBuddy 模式 | 实际请求与结果 | 对应提交 / 截图 |
| --- | --- | --- | --- |
| 待填写 | Chat | 待填写 | 待填写 |
| 待填写 | Inline Chat | 待填写 | 待填写 |
| 待填写 | Agent | 待填写 | 待填写 |

不必为演示重新引入复杂框架。4 小时版本先完成真实闭环与交付证据；
8 小时版本可追加一次真实模型配置和彩排、浏览器 E2E，模型 Key 始终留在本地环境。

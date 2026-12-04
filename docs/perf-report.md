# 性能预算核对（T141）

> 方法：本地开发环境静态核对 + 测试执行时间采样。**未在树莓派真机测量**，以下数值不是硬件预算验收结论。

## 预算对照

| 指标 | 目标 | 当前证据 | 结论 |
|------|------|----------|------|
| 语音唤醒响应 | ≤2s | Vosk 为可选依赖，本机未安装；`voice/wakeword.py` 有路径但无真机采样 | 待真机验证 |
| 本地指令反馈 | ≤0.1s | `tests/components/time_real.test.tsx` 5 项本地状态更新在 ~300ms 内完成（含 React 渲染），单次更新量级 <10ms | 本地路径推断达标 |
| AI 首片 | ≤5s | `harness/pipeline.py` 按句分片；`llm_timeout_seconds=10s` 超时按失败处理 | 超时上限高于预算，需真机测首片 |
| 触发（闹钟/任务） | ≤5s | `services/scheduler.py` 分支覆盖 94%，无真机延迟测量 | 待真机验证 |

## 降级路径

`services/resource_guard.py` 定义三档：

- `full`：全部能力。
- `lite`（CPU≥80% / 内存≥85% / 温度≥70℃）：关闭 `cloud_search`、`rich_animation`。
- `minimal`（CPU≥90% / 内存≥92% / 温度≥75℃）：再关闭 `ai_chat`、`theme_transition`；**clock / voice_wake / tasks 永不关闭**。

测试：`tests/unit/test_resource_guard.py` 5 项通过。

## 待办

1. 在树莓派 5 上安装 Vosk/piper 后测 S1–S6 的实际端到端延迟。
2. 将 AI 首片计时加入 harness 日志（`latency_ms` 已记录总耗时，需新增首片字段）。

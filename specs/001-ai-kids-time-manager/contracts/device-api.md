# 契约：设备前端 ↔ 设备后端（device-api）

**Date**: 2026-11-06 | Base URL: `http://<pi>:8100` | WS: `ws://<pi>:8100/ws`

所有 REST 响应统一包装：`{ "code": 0, "data": ..., "msg": "儿童可读消息" }`。
`msg` 一律面向儿童可读（FR-023）；原始错误仅入后端日志。设备前端不采集音频（D8），语音交互由后端管线驱动。

## REST

| 方法 | 路径 | 请求 | 响应 data |
|------|------|------|-----------|
| GET | `/api/state` | — | `{active_user_id, users: [{user_id, wake_word, pet_state, countdown, pomodoro, usage_limit}], server_time, ui: {mode, layout}}`（校时基准 FR-005；users 供双用户重连对齐，wake_word 供待机提示，ui 供容器初载 FR-038） |
| GET | `/api/status-summary?user_id=` | — | `{user_id, has_alarm, pending_task_count, countdown}`（header `status` 数据源；`has_alarm` = 存在启用闹钟；`pending_task_count` = `start_at` 为当日且状态 ∈ {pending, reminder_unconfirmed, in_progress} 的任务数；countdown 为 null 表示无进行中倒计时） |
| GET | `/api/users` | — | `[{id, name, wake_word_masked, level, points_total}]`（≤2） |
| GET | `/api/tasks?user_id=` | — | `[{id, name, duration_minutes, start_at, status, points_value}]` |
| POST | `/api/tasks` | `{user_id, name, duration_minutes, start_at\|null}`（null = 立即） | 任务 + 确认提示文案（FR-007；立即任务随即进入开始提醒流程） |
| POST | `/api/tasks/{id}/confirm-start` | — | `{countdown_id, ends_at}`（FR-008：确认后自动启动倒计时） |
| POST | `/api/tasks/{id}/cancel` | `{remark?}`（原因问答，FR-033） | `{points_awarded}`（参与分，US4 AC4） |
| POST | `/api/tasks/{id}/reschedule` | `{new_start_at, remark?}` | 复制新纪录（新 start_at，parent_task_id 关联），原纪录→rescheduled（FR-032） |
| POST | `/api/tasks/{id}/extend` | `{added_minutes, remark?}` | 复制新纪录（时长=新增时长，倒计时与积分按新增时长，parent_task_id 关联），原纪录→extended（FR-032） |
| POST | `/api/tasks/{id}/complete` | — | `{points_awarded, is_makeup}`（满分或补足差额，US4 AC1/AC5） |
| GET / POST / DELETE | `/api/alarms`、`/api/alarms/{id}` | `{user_id, trigger_time, repeat_rule}` | 闹钟列表/创建/删除（FR-006） |
| POST | `/api/pomodoro/start` | `{user_id, task_id?}` | `{session_id, phase, ends_at}`（FR-009） |
| POST | `/api/pomodoro/{id}/stop` | — | `{rounds_completed}` |
| GET | `/api/points?user_id=` | — | `{points_total, level, recent_records[]}`（FR-016） |
| POST | `/api/chat` | `{user_id, session_id, text, capability: chat\|qa\|search}` | 流式（SSE）回复分片 + `{safety_verdict}`；达限额返回 `code=chat_limit_reached` + 收尾引导文案（FR-027） |
| GET | `/api/ui-schema` | — | `{schema, theme: {name, tokens}, components[], version}`（US5；schema 含四种 `mode×layout` 布局与 transitions，FR-018/FR-038） |
| GET | `/healthz` | — | `{status}` |

## WebSocket `/ws` 推送事件

| type | payload | 对应 |
|------|---------|------|
| `pet_state` | `{user_id, state: idle\|listening\|thinking\|speaking\|happy\|sad, context}` | FR-004 六态（状态集可扩展） |
| `ui_mode` | `{mode: normal\|focus, layout: single\|dual, transition: {duration, easing}}` | FR-038 容器切场（切换四种布局组合 + 过渡动画） |
| `voice_text` | `{user_id, phase: listening\|asr_partial\|thinking\|speaking, text?}` | voice 组件文本展示与实时状态（FR-018 context.voice） |
| `voice_speak` | `{user_id, text, phase: speaking\|listening\|thinking, prompt: boolean}` | 浏览器 Web Speech 播报；过渡提示（如「我在听」「我想一想…」）同样发声，`prompt=true` 为打断确认提示并立即覆盖队列（FR-035） |
| `voice_control` | `{user_id?, action: pause\|resume\|interrupt}` | 播报控制：暂停/继续/终止当前播报（FR-035） |
| `countdown` | `{user_id, task_id?, pomodoro_session_id?, phase?: focus\|break, remaining_seconds, status}` | FR-008/FR-009 界面剩余时间；番茄阶段用 `phase` 区分工作/休息（各阶段独立 countdown） |
| `task_reminder` | `{user_id, task_id, name, kind: "pre_start" \| "start_due"}` | FR-008 开始前 1 分钟预提醒（含当前时间与任务名）；未确认时开始时间到达后重提醒 |
| `alarm_fired` | `{user_id, alarm_id, label}` | FR-006 触发提醒 |
| `alarm_cleared` | `{user_id, alarm_id}` | FR-006 关闭/贪睡/删除正在响铃的闹钟后清除前端响铃态 |
| `pomodoro` | `{user_id, phase: focus\|break, remaining_seconds, round}` | FR-009 阶段切换提示 |
| `pomodoro_stopped` | `{user_id, pomodoro_session_id, rounds_completed}` | FR-009 停止后清除前端番茄状态 |
| `points` | `{user_id, delta, balance_after, level, reason}`（`reason` ∈ task_full/task_early_complete/task_makeup/task_participant/admin_adjust） | FR-014/015 升级与到账；归零发 `task_participant`，取消发 `task_participant`，完成发本任务全额/补差（`task_full`/`task_makeup`/`task_early_complete`）。延期祖先补发以 `task_makeup` 单独落账但不单独广播，其 delta 并入完成那一条 `points`，前端按 `balance_after` 对齐总额 |
| `chat_limit` | `{user_id, remaining_seconds?, remaining_count?}` | FR-027 限额提示 |
| `theme_changed` / `schema_changed` | `{version}` | US5 AC2 下发刷新 |

## 语义约束

- 屏幕时钟常驻由前端本地渲染（FR-005），`GET /api/state` 的 `server_time` 仅作校时基准。
- 唤醒/识别/播报事件由后端音频管线产生并经 WS 推送；前端不回传音频；过渡动画期间音频管线照常运行（FR-038）。
- 前端断线重连后必须重拉 `/api/state` 与 `/api/ui-schema` 对齐快照。
- 渲染分层（FR-018）：容器按 `ui.mode`/`ui.layout` 选布局 → 按 panel 区域 + 实例 `bounds`（[x,y,w,h]，基于所属 panel）+ `show`（绑定用户 userState 白名单）过滤 + `zIndex` 绘制 → 组件注册表按 `path`（构建期注册键，不加载代码）查找已发布组件并调用 `render(context)`；组件未注册或查找失败 → 占位渲染 + 错误上报，不崩溃。
- 渲染上下文 MUST 为实时运行时状态（WS 事件聚合：pet_state/voice_text/countdown/pomodoro/points/chat_limit/ui_mode），禁止组件查库或自行请求 REST；重连仅经 `GET /api/state` 对齐一次快照（FR-018）。
- 所有含用户维度的 WS 事件 MUST 携带 `user_id`；组件不得通过 REST 反查事件归属（FR-018）。
- 宠物组件按注册表 `key`+`points` 解析等级（FR-015）；积分达升级条件时按 FR-015 派生新 UI schema 版本（替换 pet 实例 id、旧版本 `active=false`、新版本 `active=true` 并下发），容器按新版本重挂组件。

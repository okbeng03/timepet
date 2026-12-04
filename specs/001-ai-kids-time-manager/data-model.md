# Data Model: 儿童 AI 时间管理器（TimePet）

**Date**: 2026-11-06 | **库**: `device.db`（设备权威）/ `admin.db`（管理权威）——同步权威矩阵见文末，同步机制见 research.md D7

## 实体

### User 用户（≤2，FR-001）

| 字段 | 类型 | 约束 |
|------|------|------|
| id | UUID | PK |
| name | TEXT | 1–20 字符，非空 |
| wake_word | TEXT | 由家长在管理端录入（2–4 个汉字，不限字表、不依赖预设词库）；两用户互异；录入时仅校验长度并给出相近提示（无静态阈值） |
| avatar_ref | TEXT | ComponentRegistration 中的宠物组件 key |
| points_total | INTEGER | ≥0；设备端累计，与 PointsRecord 流水一致 |
| level | INTEGER | ≥1；由 points_total 与当前宠物组件定义的升级积分阈值推导，达到即生效（FR-015） |
| reminder_windows | JSON | 每日过期任务提醒时段 `[{start,end}]`，默认中午/晚上两段，后台可配（FR-029） |
| created_at / updated_at | DATETIME | 同步字段 |

权威：档案/wake_word/avatar = 管理端下发；points_total/level = 设备端上行。

### Alarm 闹钟（FR-006）

`id` UUID PK · `user_id` FK · `trigger_time` TIME · `repeat_rule` ENUM(once/daily/weekday/weekend) · `enabled` BOOL · `next_trigger_at` DATETIME · 审计时间戳。
校验：时刻合法；repeat_rule 互斥取一；once 触发后自动禁用。贪睡（snooze）：语音"过一会提醒"将 next_trigger_at = now + offset（默认 5 分钟，可指定），不改 repeat_rule；once 闹钟贪睡后在延后时刻触发并禁用。权威：设备（家长经管理端改 → 下发）。

### Task 任务（FR-007/FR-008/FR-032，Clarification Q3 + CHK014 九态）

`id` UUID PK · `parent_task_id` FK→Task nullable（改期/延期链，便于评估追溯）· `user_id` FK · `name` TEXT(1–50) · `duration_minutes` INT(创建 1–180；延期新纪录 = 新增时长，上限后台可配；倒计时与积分均按新增时长计) · `start_at` DATETIME（立即 = 创建确认时刻；未来 = 设定时刻）· `points_value` INT(≥0，由积分规则计算) · `status` ENUM(pending/reminder_unconfirmed/in_progress/time_ended/ended_unconfirmed/completed/rescheduled/cancelled/extended) · `remark` JSON nullable（改期/延期/取消原因问答：{action, question, answer, created_at}，AI 友好询问后保存，FR-033；供 harness 任务拆分等参考）· 审计时间戳。

**状态机（九态严格区分，CHK014）**：

```text
pending ──(开始时间前 1 分钟语音预提醒"当前时间，任务即将开始" 发出)──> reminder_unconfirmed
reminder_unconfirmed ──(用户确认，倒计时自确认时刻起算)──> in_progress
reminder_unconfirmed ──(语音改期：复制新纪录[新 start_at]并 parent_task_id 关联，原纪录仅更新状态)──> rescheduled
reminder_unconfirmed ──(语音取消)──> cancelled
in_progress ──(倒计时归零，结算参与分并语音发起完成确认询问)──> time_ended
in_progress ──(用户提前确认完成，倒计时停止)──> completed
time_ended ──(用户确认完成)──> completed
time_ended ──(语音延期：按新增时长复制新纪录并 parent_task_id 关联，原纪录仅更新状态)──> extended
time_ended ──(确认询问超时未答[后台可配，默认 5 分钟]或明确表示未完成)──> ended_unconfirmed
ended_unconfirmed ──(语音补确认)──> completed
ended_unconfirmed ──(语音延期，复制规则同上)──> extended
```

**状态语义**：pending 待开始；reminder_unconfirmed 开始提醒未确认（预提醒已发、未确认开始）；in_progress 进行中；time_ended 时间已结束（倒计时归零、参与分已结算，等待完成确认应答）；ended_unconfirmed 结束未确认（确认询问超时，仅状态标记、不重复发分，仍可补确认或延期）；completed 已完成；rescheduled 已改期；cancelled 已取消；extended 已延期（时间结束、未完成、增加时长）。

**积分规则**（FR-014，US4）：倒计时归零进入 time_ended 时即发放参与分（满分 × 60% × min(参与时长/计划时长, 1)，参数后台可配），ended_unconfirmed 仅标记确认超时、不重复发分；completed → 补足至满分 `points_value`（基准按任务时长）；中途取消 → 参与分；提前确认完成 → 全额满分（reason `task_early_complete`）。延期新纪录的时长、倒计时与自身积分仅对应新增部分；新纪录完成时沿 `parent_task_id` 向上补足祖先 extended 记录的剩余差额（差额 = 该纪录满分 − 已发），按 `task_makeup` 记账，整链累计不超过一次性完成的满分。多次延期逐层补差且幂等；取消或超时未完成不补发。改期/延期均复制新纪录、原纪录仅更新状态、`parent_task_id` 关联。权威：设备。

### Countdown 倒计时（FR-008，SC-003 ±5s）

`id` PK · `task_id` FK nullable · `pomodoro_session_id` FK nullable · `phase` ENUM(focus/break) nullable（番茄阶段倒计时）· `total_seconds` INT · `started_at` · `ends_at` · `status` ENUM(running/finished/cancelled)。每段专注/休息各为一个独立 countdown（FR-009）；任务累计专注时长 = 各 `phase=focus` 的 countdown 时长之和，`phase=break` 不计入参与时长（FR-014）。权威：设备。

### PomodoroSession 番茄钟（FR-009）

`id` PK · `user_id` FK · `task_id` FK nullable · `focus_minutes` INT(默认 25) · `break_minutes` INT(默认 5) · `rounds_completed` INT(≥0) · `status` ENUM(focusing/breaking/paused/finished) · `started_at`。番茄钟可独立于任务运行（task_id 为空）；关联任务时积分与倒计时按任务规则处理（专注段与休息段各启动独立 Countdown，`phase` 标识）；所有番茄钟的专注/休息切换均语音与界面提示；任务拆分产生的番茄钟也一样（FR-008/FR-009）。权威：设备。

### PointsRecord 积分记录（FR-014/FR-016）

`id` PK · `user_id` FK · `task_id` FK nullable · `delta` INT · `reason` ENUM(task_full/task_early_complete/task_participant/task_makeup/admin_adjust) · `balance_after` INT · `created_at`。
规则：只追加不改写；`balance_after` 必须与 User.points_total 一致；task_participant 分值 = 满分 × 60% × min(参与时长/计划时长, 1)（FR-014）；task_early_complete 为倒计时结束前确认完成，delta 按满分（已有流水则补差）记，用于后续按实际用时优化计划时长配置。**设备端积分只增不减**；管理员扣分经 `admin_adjust`（负 delta，须记录操作人与原因，防作假）。权威：设备（管理员扣分由管理端写入并下发）。

### UsageLimit 使用限额（FR-027）

`user_id` PK/FK · `daily_chat_seconds` INT nullable · `daily_chat_count` INT nullable · `used_seconds_today` INT · `used_count_today` INT · `reset_date` DATE（每日零点重置）· `closing_script` TEXT nullable（限额收尾话术，后台配置，FR-027）。
权威：限额配置 = 管理端下发；当日用量 = 设备端上行。达限后 chat 能力拒绝，时间管理类意图不受限；未配置（限额字段为 null）即不限制；closing_script 为空时使用默认收尾话术（CHK025）。

### UiSchema（FR-018/FR-022/FR-038，US5）

`id` PK · `version` INT 单调递增 · `name` TEXT · `definition` JSON · `origin` ENUM(admin/device_upgrade) · `parent_version` INT nullable（升级派生来源版本，FR-015）· `active` BOOL（全库唯一 active）。

`definition` 结构：`viewport{width,height,orientation,pixelRatio(默认 1)}` · `themes`（主题名引用，决定生效主题）· `background{type: color|image|component, color?, asset?, component?}`（三选一互斥；**默认铺满 viewport、`zIndex=-1`、不参与实例排序**）· `definitions{modes[normal,focus], layout[single,dual], panels[header,body,footer], users[user1,user2]}` · `layouts[4]`（每种 = {mode, layout, panels{header|body|footer:{bounds, children[]}}}，四组合必须齐全）· `transitions{default{duration,easing}, rules[{from,to,duration,easing}]}`（**`from/to` 仅取 mode：normal|focus；single↔dual 布局变化用 default**）。

坐标约定：**panel `bounds` 为 viewport 内的互斥区域（header/body/footer 不重叠，示例 800×480：header [0,0,800,40]、body [0,40,800,400]、footer [0,440,800,40]）；实例 `bounds` 相对所属 panel 左上角**，越界即校验失败（FR-018）。系统内置一份默认 schema（四种 mode×layout 组合布局见 spec「默认组件与四种 mode×layout 组合布局」），后台可覆盖。

组件实例字段：`id`（全局唯一；**绑定用户实例同一 (user, component) 唯一；未绑定用户实例按 (panel, component) 唯一**）· `component`（注册表 name）· `user`（可选，绑定用户；single 默认 user1）· `show`（**绑定用户的 userState 白名单**——normal = 该用户无进行中倒计时、focus = 该用户有倒计时；未绑定用户的实例按全局 mode 过滤；可选）· `bounds`（[x,y,w,h]，x/y 为左上角，**基于所属 panel 的坐标**，非 viewport 坐标）· `align` ENUM(left/center/right) · `verticalAlign` ENUM(top/middle/bottom) · `zIndex`（可选）· `key`（仅分级组件如 pet，用于等级解析；**pet 实例必填**）。

规则：组件必须存在于注册表且其 `panels` 白名单允许所在 panel；**每用户至多 1 个 pet 与 1 个 countdown 实例**（同一 (user, component) 在四组合中唯一，避免界面堆积、保持专注）；**`date`/`time` 在任一组合中各至多 1 个实例**；pet 实例 `key` 必填；实例 bounds 不得超出所属 panel 区域；未注册/加载失败 → 占位 + 错误日志（US5 AC3）；设备仅应用最新激活版本（CHK006）。权威：管理端。

### Theme 主题（FR-022，宪法设计令牌）

`id` PK · `name` TEXT 唯一（如 default/night）· `tokens` JSON（`colors{primary,secondary,background,accent,success,warning}` · `font{family,size,weight}` · `spacing{xs,sm,md,lg}` · `sizes{small,medium,large}` · `countdown{blueAbove: 0.5, greenAbove: 0.25, yellowAbove: 0.1}` 四档着色阈值，FR-039）· `version` INT · `updated_at`。
规则：支持多主题集合，**由 UI schema 的 `themes` 字段引用决定生效主题（Theme 无独立 active 概念，A3 决议）**；设备按令牌渲染，禁止硬编码样式值（宪法 III）；`font.size` 单位 px，`sizes` 为字号档位（small/medium/large → 16/24/36px）。权威：管理端；下发后设备 WS `theme_changed` 触发重绘（US5 AC2）。

### ComponentRegistration 组件注册（FR-015/FR-022）

`id` PK · `key` TEXT（同类组件组标识，如 pet）· `name` TEXT（组件分类名，实例 `component` 引用此值）· `label` TEXT · `level` INT(≥1，**1 为最小等级、随积分递增可无限扩展**；仅 pet 分级) · `points` INT(≥0，所需积分，随 level 递增) · `path` TEXT（构建期组件注册键/引用规则；组件代码随构建发布，不做运行时加载）· `panels` TEXT[]（允许放置的 panel 白名单）· `version` TEXT · `enabled` BOOL。
规则：`(key, level)` 唯一；非 pet 组件 `level` 固定 1；宠物渲染按 `user.points_total` 在同 `key` 注册项中选 `points ≤ 积分` 且 `points` 最大的注册项（points 随 level 递增；同 points 取 level 更小者即最低等级形象），积分达升级条件时按 FR-015 派生新 schema 版本（替换 pet 实例 id、旧版本 `active=false`、新版本 `active=true` 并下发，版本链上行管理端）；未注册/加载失败 → 占位 + 错误日志。内置默认注册项：`date`/`status`/`time`/`countdown`/`pet`(level 1)/`voice`（FR-039，随种子数据创建，可被后台覆盖）。权威：管理端。

### RenderContext 渲染上下文（FR-018，非持久化运行时契约）

`{mode: normal|focus, layout: single|dual, active_user_id, users: [{user_id, user_state: normal|focus（该用户自身是否有进行中倒计时）, level, points_total, pet_state: idle|listening|thinking|speaking|happy|sad, voice: {phase: idle|listening|asr_partial|thinking|speaking, text?}, countdown: {task_id, remaining_seconds, status}|null, pomodoro: {phase, remaining_seconds, round}|null, usage_limit: {reached, remaining}}], transition: {from, to, duration, easing}|null, theme: tokens}`。

规则：上下文是**实时运行时状态快照**，由设备前端状态 store 提供，状态源为 WS 事件（`pet_state`/`voice_text`/`countdown`/`pomodoro`/`points`/`chat_limit`/`ui_mode`/`theme_changed`/`schema_changed`），**MUST NOT 从数据库或 REST 查询业务数据**；仅在断线重连后通过 `GET /api/state` 对齐一次快照。容器只读传入，组件 `render(context)` 依上下文渲染（如倒计时组件读取绑定用户的 `countdown`，宠物组件读取 `pet_state` 与 `level`），组件不得写业务状态、不得自行拉取数据。

### Conversation 对话会话（FR-034）

`id` PK · `user_id` FK · `started_at` · `last_interaction_at` · `status` ENUM(active/closed) · `close_reason` ENUM(gap/topic_change/limit/manual) nullable · `summary` TEXT nullable（会话摘要，关闭时压缩生成并注入后续上下文）。
规则：相邻交互间隔 > 阈值（默认 5 分钟，后台可配）或话题变化 → 关闭当前会话并开启新会话（FR-034）。权威：设备。

### LlmRecord（FR-021）

`id` PK · `device_record_id` UUID（幂等）· `user_id` FK nullable · `session_id` FK→Conversation（会话窗口，FR-034）· `capability` ENUM(chat/qa/search/task_split) · `model` TEXT · `prompt_summary` TEXT · `response_summary` TEXT · `latency_ms` INT · `token_usage` JSON · `safety_verdict` ENUM(pass/filtered/blocked) · `created_at` · `evaluation` JSON nullable {rating ENUM(good/bad), category, note}。
权威：记录由设备生成上行；evaluation 由管理端写入，不回写设备；标注过的记录可沉淀为回归测试样例（EvalTestCase，FR-028）。`blocked` 记录的响应内容不下发前端（FR-023）。

### EvalTestCase 回归测试样例（FR-028）

`id` PK · `source_record_id` FK→LlmRecord nullable · `capability` ENUM(chat/qa/search/task_split) · `category` TEXT · `input` TEXT · `expected_criteria` TEXT（判定标准，供规则与 LLM-as-judge 使用）· `enabled` BOOL · `created_at`。
权威：管理端内部数据，不参与设备同步。

### EvalRun / EvalResult 评估执行与结果（FR-028）

EvalRun: `id` PK · `triggered_by` FK→AdminUser（手动确认执行）· `status` ENUM(running/finished/interrupted) · `started_at` · `finished_at` · `token_usage` JSON · `summary` JSON（通过率/分能力统计）。
EvalResult: `id` PK · `run_id` FK · `test_case_id` FK · `verdict` ENUM(pass/fail/error) · `score` NUMERIC nullable · `judge_output` TEXT · `created_at`。
权威：管理端内部数据；EvalRun 仅手动触发，中断时已完成样例结果保留。

### PromptVersion 提示词版本（FR-031）

`id` PK · `scope` ENUM(persona/safety/search_summary/...) · `version` INT 单调递增 · `content` TEXT · `eval_run_id` FK nullable（验证该版本的评估执行）· `note` TEXT · `created_at`。
规则：只追加不改写（前后对比以版本为单位）；激活版本经 sync-api 下发设备运行时生效。权威：管理端（内容）→ 设备（使用）。

### Memory 记忆（FR-013）

`id` PK · `user_id` FK · `kind` ENUM(preference/summary/fact) · `content` TEXT · `expires_at` nullable · `updated_at`。
规则：每用户上限默认 50 条，超限摘要压缩（边界"单次对话过长"）；记忆由对话内容与用户显式反馈驱动，管理端评估标注不直接生成记忆（FR-013/FR-028）。权威：设备。

### 唤醒词规则（FR-001/FR-030，CHK033 决议）

唤醒词由孩子决定、家长在管理端录入文本（2–4 个汉字，不限字表），不依赖预设词库；设备端据此动态生成 Vosk 关键词表（含发音/拼音生成，无需人工音素标注）。两用户唤醒词互异；录入时仅校验字符长度（2–4 个汉字）并给出相近提示（无静态阈值），实际效果以待机期唤起记录（WakeAttempt，FR-030）持续评估并经后台调整。权威：管理端（`user_profile.wake_word` 下发）。

### WakeAttempt 唤起尝试记录（FR-030）

`id` PK · `user_id` FK nullable · `matched_phrase` TEXT · `utterance_text` TEXT nullable · `outcome` ENUM(success/no_match/false_accept/ambiguous)（唤起成功/漏唤醒/误唤醒/并发歧义）· `created_at`。
统计口径：误唤醒率 = false_accept / 待机期有效语音片段数；漏唤醒率 = no_match / (no_match + success)；并发歧义（ambiguous）单独计数，不参与两率。
权威：设备（上行）；仅记录识别文本与判定元数据，供管理端评估唤醒词效果（误唤醒/漏唤醒）；并发唤醒歧义事件（同时识别到两个唤醒词、按 FR-002 未进入对话）同样记录（outcome=ambiguous）供评估。

### SyncQueue 同步出站队列（device.db 专用）

`id` PK · `entity_type` TEXT · `entity_id` UUID · `op` ENUM(upsert/delete) · `payload` JSON · `state` ENUM(pending/sent/failed) · `attempts` INT · `last_error` TEXT · 审计时间戳。
状态机：pending ──发送成功──> sent；失败 ──> failed(attempts+1, 指数退避)──> pending 重试。

### AdminUser 管理账号（FR-019）

`id` PK · `username` TEXT 唯一 · `password_hash` TEXT(bcrypt) · `role` ENUM(parent/admin) · `created_at`。
会话有效期 1 天（绝对过期，需重新登录）；密码强度中等（≥8 位，含大小写与数字）；连续登录失败不锁定账户，仅记录失败日志（CHK032 决议）。

### ProviderConfig 云端服务配置（FR-036）

`id` PK · `kind` ENUM(llm/search) · `provider` TEXT（openai_compatible / bing / tavily 等）· `base_url` TEXT nullable · `api_key_ref` TEXT（加密存储引用，仅 admin 可见）· `enabled` BOOL · `updated_at`。
权威：管理端（经 sync 下发设备）。

### SceneModelRoute 场景模型路由（FR-036）

`id` PK · `scene` ENUM(chat/qa/search_summary/task_split/intent) · `config_id` FK→ProviderConfig · `model` TEXT · `params` JSON nullable（温度/最大输出等）· `updated_at`。
规则：每个场景绑定一个 LLM 配置与模型（如意图理解用轻量模型、知识问答用大模型）；未配置场景回退默认 ProviderConfig。权威：管理端（经 sync 下发设备）。

## 同步权威矩阵

| 实体 | 权威 | 方向 |
|------|------|------|
| Task / Countdown / PomodoroSession / PointsRecord / Memory / LlmRecord / 当日用量计数 | 设备 | 上行 |
| User 档案与 wake_word / UsageLimit 配置 / UiSchema（后台编辑）/ Theme / ComponentRegistration / 积分规则 / 番茄钟时长配置 / ProviderConfig / SceneModelRoute | 管理 | 下发 |
| UiSchema 升级派生版本（origin=device_upgrade） | 设备生成 | 上行（管理端保留版本链并置激活后回下发） |
| User.points_total / level | 设备 | 上行 |
| LlmRecord.evaluation | 管理 | 仅存管理端 |
| PromptVersion | 管理 | 下发（激活版本） |
| EvalTestCase / EvalRun / EvalResult | 管理（内部） | 不同步 |

冲突裁决：权威方字段优先；非权威方字段按 `updated_at` LWW；幂等键 = `entity_type/entity_id/updated_at`。

## 校验规则汇总（源自 FR）

- FR-001：User 全表 ≤2；wake_word 由家长录入 2–4 个汉字（不限字表）、两用户互异、不依赖预设词库、不设静态相似度阈值（CHK033）
- FR-007：Task.start_at 必填（立即或未来时刻）；duration_minutes ∈ [1,180]
- FR-008：Task 开始前 1 分钟预提醒（含当前时间与任务名）；确认后倒计时自确认时刻起算；拆分为番茄钟执行时每次专注/休息切换都语音提醒
- FR-032：改期/延期复制新任务纪录（parent_task_id 关联原纪录），原纪录仅更新状态、不计分
- FR-034：会话窗口按"相邻交互间隔 ≤ 默认 5 分钟且话题一致"判定；关闭会话时生成摘要注入后续上下文
- CHK030：录音文件仅设备本地 7 天滚动删除，不入库、不上行；识别文本与记录长期保留
- FR-036：SceneModelRoute 每场景唯一绑定；api_key 不得明文落库或下发日志
- FR-037：云端失败/超时（默认 10s）统一按失败处理；任务拆分失败回退不拆分
- FR-005：`time` 组件承担 body 常驻时钟（`date` 仅在 header）；任一组合 `date`/`time` 各至多 1 个实例
- FR-018：四种 mode×layout 组合必须齐全；实例 id 全局唯一，绑定用户实例同一 (user, component) 唯一，未绑定实例按 (panel, component) 唯一；每用户至多 1 个 pet / 1 个 countdown 实例；pet 实例 `key` 必填；组件必须在注册表且符合 `panels` 白名单；background 三选一互斥、铺满 viewport、`zIndex=-1`；panel 区域互斥不重叠；实例 bounds 基于所属 panel 且不得越界
- FR-038：mode = 任一用户有进行中倒计时 ? focus : normal；layout = 已配置用户档案数 1→single / 2→dual；userState 按用户自身倒计时判定，实例 `show` 以绑定用户 userState 过滤（未绑定按全局 mode）；transitions 仅按 mode 键（single↔dual 用 default）；过渡动画不阻塞语音交互
- FR-015：宠物等级按 `points ≤ 积分且 points 最大` 解析（points 随 level 递增，level≥1 且 1 最小、可无限扩展）；积分达升级条件时派生新 schema 版本（`origin=device_upgrade`、`parent_version` 指向原版本、pet 实例 id 已替换），旧版本 `active=false`、新版本 `active=true` 并下发；`(key, level)` 唯一
- FR-009：番茄每个专注/休息段各一个 Countdown（`phase` 标识）；`phase=break` 不计入参与时长
- FR-014：PointsRecord.delta 必须与 reason 对应规则一致（task_participant = 满分 × 60% × min(参与时长/计划时长, 1)）；balance_after 与 points_total 校验一致；参与时长按 countdown 累计（番茄仅 `phase=focus` 计入）
- FR-023：safety_verdict = blocked 的响应内容不得下发设备前端
- FR-027：UsageLimit 达限后 chat 能力拒绝；时间管理类意图不受限
- FR-025：闹钟/任务/进行中倒计时在重启恢复流程中按持久化状态重建调度
- FR-030：WakeAttempt 仅记录识别文本与判定元数据，用于唤醒词效果评估，不落音频
- FR-028：EvalRun 仅由管理员手动触发执行；中断时已完成样例结果保留
- FR-031：PromptVersion 只追加不改写，同一 scope 激活版本唯一

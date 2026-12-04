# 综合需求质量清单（Comprehensive）：儿童 AI 时间管理器（TimePet）

**Purpose**: 在进入 `/speckit.tasks` 前，对规格/计划/数据模型/契约的书面需求做质量校验——测的是"需求写得对不对"，而非"实现行不行"
**Created**: 2026-11-06
**Feature**: [spec.md](../spec.md) | 关联：[plan.md](../plan.md)、[data-model.md](../data-model.md)、[contracts/](../contracts/)、[research.md](../research.md)

**Note**: 本清单由 `/speckit.checklist` 生成（焦点：综合覆盖 · 深度：标准审查 · 使用者：作者自检）。

## 需求完整性（Requirement Completeness）

- [x] CHK001 - 是否为每项云端 AI 能力（闲聊/知识问答/联网检索/任务拆分）分别定义了失败或超时时的降级行为要求？[Completeness, Spec §FR-010~013] → 已回写 FR-037 + 边界情况 + research D5：失败与超时（默认 10s 可配）均按失败处理、友好告知可重试、不静默；任务拆分失败回退不拆分；本地时间管理不受影响
- [x] CHK002 - 是否为宠物五种状态（idle/listening/thinking/speaking/happy）逐一定义了进入触发条件与退出条件？[Completeness, Spec §FR-004] → 已回写 FR-004：各状态触发上下文明确，状态集可扩展（sad），动画非强制
- [x] CHK003 - 是否为闹钟四种重复规则（单次/每天/工作日/周末）分别定义了触发后与被关闭后的行为？[Completeness, Spec §FR-006] → 已回写 FR-006 与 Alarm 贪睡语义：直接结束按重复规则推进；"过一会提醒"默认 5 分钟可指定
- [x] CHK004 - 是否定义了番茄钟中途暂停、放弃时的进度与积分处理要求？[Gap, Spec §FR-009/FR-014] → 已回写 FR-009/PomodoroSession：可独立于任务运行；关联任务时按任务规则
- [x] CHK005 - 是否定义了管理端 LLM 评估结果（good/bad）如何回流影响过滤规则或提示优化的闭环要求？[Gap, Spec §FR-021/FR-013] → 已决议（业界方案 2+5+3 组合）：FR-028 重写（标注沉淀测试集、评估手动确认执行、安全类自动下发）、新增 FR-031（prompt 版本管理 + 前后对比）、新增 EvalTestCase/EvalRun/EvalResult/PromptVersion 实体；Memory 撤销 experience（个性化记忆由对话驱动）
- [x] CHK006 - 是否定义了设备长时间离线期间后台多次变更配置（schema/主题/组件版本错位）后的对齐要求？[Gap, Plan D7] → 已回写 UiSchema/research D7：仅应用最新版本，单界面单版本

## 需求清晰度（Requirement Clarity）

- [x] CHK007 - "自然、友好的对话语气"是否有可验证的判定标准（如评估维度或话术约束）？[Clarity, Spec §FR-010] → 已回写 FR-010：system prompt 约束 + 管理端 LLM 评估检验
- [x] CHK008 - "通俗、适合儿童理解"是否有量化或分级标准（如词汇等级、句长）？[Clarity, Spec §FR-011] → 已回写 FR-011：同上机制
- [x] CHK009 - 唤醒词"相似度校验通过"的判定方法与阈值是否明确？[Clarity, Spec 边界情况 1 / data-model WakeWordPreset] → 已回写 FR-030/WakeAttempt：无静态阈值，以待机期唤起成败记录评估
- [x] CHK010 - "固定参与分"的数值范围与确定主体（默认值/后台可配）是否明确？[Clarity, Spec §FR-014] → 已回写 FR-014：时长基准 + 参与分公式"满分×60%×min(参与时长/计划时长,1)"；另新增 FR-029 过期任务提醒、FR-013 拆分时长评估提示
- [x] CHK011 - 升级阈值与等级曲线是否给出默认参数或至少定义了配置粒度与生效时机？[Clarity, Spec §FR-015 / data-model User.level] → 已回写 FR-015/ComponentRegistration：阈值由宠物组件定义，达到即生效
- [x] CHK012 - 达到聊天限额后"礼貌收尾并引导做任务"的收尾行为是否有明确话术/动作要求？[Clarity, Spec §FR-027] → 已回写 FR-027：话术后台配置（UsageLimit.closing_script），动作经宠物状态扩展（sad）

## 需求一致性（Requirement Consistency）

- [x] CHK013 - 任务开始流程在 FR-008、US2 AC3/AC4 与 data-model 状态机三处描述是否完全一致（提醒→确认→自动倒计时）？[Consistency] → 已统一为：开始前 1 分钟语音预提醒"当前时间，任务即将开始"→ 确认后倒计时自确认时刻起算；所有番茄钟切换均语音与界面提示，任务拆分产生的番茄钟也一样（FR-008/009/013、US2 AC3/AC4、data-model 状态机、device-api、quickstart 同步）
- [x] CHK014 - 任务状态"待确认"仅指倒计时结束待完成确认，还是也含开始提醒待确认？两个语境是否会引起状态机歧义？[Consistency, data-model Task] → 已决议为九态严格区分（pending/reminder_unconfirmed/in_progress/time_ended/ended_unconfirmed/completed/rescheduled/cancelled/extended）；改期/延期复制新纪录并 parent_task_id 外键关联，原纪录仅更新状态便于评估追溯（FR-032 新增；spec/data-model/device-api/research 同步）
- [x] CHK015 - 断网行为在 FR-024、边界情况与 sync-api 契约三处描述是否一致（本地功能范围、AI 提示、恢复后同步）？[Consistency] → 核验一致：FR-024 与边界情况的本地功能列表及 AI 提示逐字相同；sync-api 仅约定恢复后同步顺序（先上行清队列再拉增量），无冲突表述，无需修改
- [x] CHK016 - SC-002（一次成功率 ≥90%）与 FR-003/SC-001（唤醒 ≤2s）对语音管线的延迟与精度预算是否互不冲突？[Consistency, Spec §SC-001/002] → 核验一致：维度正交（精度 vs 时延），SC-002 显式限定安静环境，research D3 已论证可同时满足，无互斥表述，无需修改

## 验收标准质量（Acceptance Criteria Quality）

- [x] CHK017 - SC-007（80% 儿童独立完成闭环）是否定义了测量方法、样本来源与"独立完成"的判定口径？[Measurability, Spec §SC-007] → 已回写 SC-007 验证方式：抽样首用会话记录 + 人工筛查；"独立完成"= 无成人求助表述、无超时中断依次完成四环节；样本 = 真实首用会话 + 引导测试会话
- [x] CHK018 - SC-008（不当内容 100% 拦截）是否定义了测试样例集的规模、来源与维护责任？[Measurability, Spec §SC-008] → 已回写 SC-008 验证方式：样例来源 = 聊天记录反馈（"听不懂""你这样说不对"）+ 人工筛查（同步标记是否含不当内容）；沉淀回归测试集维护，初始 ≥50 例；引导话术人工复核
- [x] CHK019 - SC-010 中"高强度语音交互"是否量化（如指令频率、对话轮次）？[Measurability, Spec §SC-010] → 已回写：会话窗口定义（FR-034，间隔 ≤5 分钟且话题一致为同一会话，否则新会话并摘要压缩）；高强度 = 同会话持续 ≥30 分钟语音交互（参考 ≥30 轮）
- [x] CHK020 - 全部验收场景是否都能在不依赖实现细节的前提下客观执行（技术无关性）？[Measurability, Spec 用户场景] → 核验通过：全部场景以用户可观测行为与业务术语表述，SC-003/SC-004/SC-010 的偏差与反馈均可外部观测；SC-008 样例集缺口已由 CHK018 决议补全，无需修改场景本身

## 场景覆盖（Scenario Coverage）

- [x] CHK021 - 是否定义了两个用户同时（或近乎同时）说出各自唤醒词的并发识别要求？[Coverage, Gap] → 已决议（方案 C）：并发唤醒均不进入对话、语音提示"一个一个来"，待下一次单一唤醒词识别后进入对应用户；已回写 FR-002、边界情况、WakeAttempt（并发歧义事件记录供 FR-030 评估）
- [x] CHK022 - 是否定义了儿童在宠物 speaking 期间连续插话、多轮打断的交互要求？[Coverage, Spec §US1 AC4] → 已回写 US1 AC4（可连续多次打断、2 秒内停播进入聆听、上下文不丢）与边界情况（不重复已播报内容）
- [x] CHK023 - 是否定义了设备离线多日后重连、批量同步遇冲突时用户可见的行为要求？[Coverage, Gap, Plan D7] → 已回写 sync-api 行为规则：重连同步静默、不阻塞本地使用、多日积压后台完成、冲突自动裁决无感知
- [x] CHK024 - 是否定义了同步上行部分失败（accepted/rejected 混合）时设备侧的数据一致性要求？[Coverage, Gap, contracts/sync-api] → 已回写 sync-api：accepted 出队/rejected 重试至死信、设备本地数据不回滚、积分幂等防重复
- [x] CHK025 - 是否定义了家长从未配置限额/积分规则时系统默认行为的要求？[Coverage, Gap, Spec §FR-014/027] → 已回写假设与 UsageLimit：限额未配置=不限制、积分参数未配置=默认规则、收尾话术为空=默认话术、组件阈值未配置=组件默认

## 边界情况覆盖（Edge Case Coverage）

- [x] CHK026 - 是否定义了系统时钟被手动修改、时区变化对闹钟/任务调度的影响处理要求？[Edge Case, Gap] → 已回写假设与 research D10：设备端无时钟修改入口、联网自动校时、不处理时区变更、测试 mock 系统时钟
- [x] CHK027 - 是否定义了 SQLite 数据损坏或磁盘空间不足时的数据保护与恢复要求？[Edge Case, Gap, FR-025] → 已回写假设与边界情况：不做专项防护，设备/管理端分离且持续同步，损坏经重置设备由同步恢复（管理端即备份）
- [x] CHK028 - 是否定义了云端 LLM 返回超长响应时的截断策略与播报时长上限要求？[Edge Case, Gap, Spec §FR-012] → 已决议：采用流式 TTS（LLM 流式输出按句合成播报，知识问答优先，满足 SC-005 首字延迟）；播报期打断改为二次确认——暂停并询问"还没讲完，要打断吗？"，确认才终止，否定/超时（默认 5 秒）继续；已回写 FR-035、US1 AC4、边界情况、research D3；LLM 超长截断接受现状
- [x] CHK029 - 是否定义了任务开始提醒多次未被确认后的最终处置（放弃/顺延/取消）要求？[Edge Case, Spec 边界情况] → 已回写边界情况与 FR-029：状态持续保留、系统不自动处置，管理端提供过期未完成任务与提醒次数统计供家长沟通

## 非功能需求（Non-Functional Requirements）

- [x] CHK030 - 儿童语音数据（录音、识别文本）的留存期限、存储位置与删除要求是否定义？[Completeness/Privacy, Gap]（宪法/规划 Deferred 项） → 已回写假设与校验规则：录音仅设备本地保留近一周（7 天滚动删除）、不上行不参与同步、管理端不存音频；识别文本与交互记录长期保留
- [x] CHK031 - Pi 5 同时承载浏览器 kiosk、音频管线与调度器时的资源占用（内存/CPU）上限要求是否定义？[Completeness, Gap] → 已回写 plan Resource Budgets（行业标准）：CPU/内存 ≤80%；SoC 温度 soft 80°C / hard 85°C（树莓派官方阈值）；降级序列（云端 AI/TTS → ASR → 保本地时间管理），75°C/70% 恢复
- [x] CHK032 - 管理端会话有效期、密码强度与连续失败锁定要求是否定义？[Completeness, Gap, Spec §FR-019] → 已回写 FR-019/假设/AdminUser/admin-api：会话 1 天绝对过期、密码中等（≥8 位含大小写与数字）、失败不锁定仅记日志

## 依赖与假设（Dependencies & Assumptions）

- [x] CHK033 - "唤醒词走预设词库"假设是否验证了词库规模、中文音节覆盖与年龄段适配？[Assumption, Spec 假设 / research D3] → 已决议：不走预设词库——由孩子决定、家长在管理端录入 2–4 个汉字（不限字表，2026-11-06 analyze 调整），设备端动态生成 Vosk 关键词表；移除 WakeWordPreset 实体与下发类型；识别效果由 WakeAttempt 持续评估
- [x] CHK034 - LLMProvider/SearchProvider 的可配置性是否已作为需求写入（而非仅存在于 research 决策）？[Dependency, Gap, research D4] → 已回写 **FR-036** + ProviderConfig/SceneModelRoute 实体 + admin-api 端点 + sync 下发类型：后台配置 Provider（无需改代码），支持按场景分模型（意图理解轻量/知识问答大模型），API Key 仅 admin 可见
- [x] CHK035 - Vosk/piper 中文模型在 Pi 5 上的实时性假设是否设置了验证关卡（如 quickstart 中的测量点）？[Assumption, research D3 / quickstart] → 已决议 B：不设发布门禁，在 research D3 登记已知风险（quickstart 仅保留唤醒 ≤2s 与首答 ≤5s 两项预算核验）；缓解策略为小模型 + profiling 驱动，不达标再降级

## 歧义与冲突（Ambiguities & Conflicts）

- [x] CHK036 - 积分"按任务时长/难度加权"中"难度"由谁定义、依据什么标准？[Ambiguity, Spec §FR-014] → 已决议：不设难度维度，分值 = 任务时长对应分值（映射表后台配置）；已回写假设与 admin-api `/points/rules`
- [x] CHK037 - "适合 6–12 岁儿童"是否需要按年龄段分档语言反馈，还是统一口径？[Ambiguity, Spec §FR-010] → 已决议：不分档，统一口径由 system prompt 约束（CHK007/008 机制）；已回写假设
- [x] CHK038 - "常驻显示时间"与夜间/熄屏节能策略是否冲突（是否定义熄屏后唤醒方式）？[Ambiguity, Spec §FR-005] → 已决议：熄屏为可选节能态，熄屏期间仅保证语音唤醒可用，唤醒后点亮屏幕并恢复常驻时钟；已回写 FR-005

## Notes

- 逐项勾选：`[x]`；发现的需求缺口先回写 spec（Clarifications 或新增 FR）再进入 `/speckit.tasks`
- [Gap] = 规格未覆盖，需补充；[Ambiguity] = 表述不可客观验证，需量化；[Assumption] = 假设未经验证，需关卡
- 需求质量维度参考宪法四原则：I 代码质量（类型化）、II 测试标准（可测性）、III UX 一致性、IV 性能预算

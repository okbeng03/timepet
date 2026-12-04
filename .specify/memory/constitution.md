<!--
=== SYNC IMPACT REPORT ===
Version change: (未批准的初始模板, 无版本) → 1.0.0
变更类型: 初始批准 (Initial ratification)
Modified principles (占位符首次填充为具体原则, 无重命名):
  - [PRINCIPLE_1_NAME] → I. 代码质量
  - [PRINCIPLE_2_NAME] → II. 测试标准（不可协商）
  - [PRINCIPLE_3_NAME] → III. 用户体验一致性
  - [PRINCIPLE_4_NAME] → IV. 性能要求
Added sections: 核心原则 (4 项), 质量门禁, 开发工作流, Governance (填充完成)
Removed sections: PRINCIPLE_5 占位槽 (用户明确要求 4 项原则, 未使用)
Templates requiring updates:
  ✅ .specify/templates/plan-template.md — Constitution Check 门禁已细化为本宪法四项原则
  ✅ .specify/templates/tasks-template.md — 测试任务由 OPTIONAL 改为 MANDATORY (对齐原则 II);
     Polish 阶段新增性能预算验证与 UX 一致性走查 (对齐原则 III/IV)
  ✅ .specify/templates/spec-template.md — 已核对, 无需修改 (Success Criteria 强制章节
     已满足可测量性要求)
  ✅ .codebuddy/commands/speckit.*.md — 已核对, 均为通用宪法引用, 无过时代理专属名称
  ✅ README.md / docs/ — 尚不存在, 无需更新
Follow-up TODOs: 无
-->

# TimePet Constitution

## 核心原则

### I. 代码质量

代码可读性与可维护性优先于交付速度，质量门禁不得为进度妥协。

- 所有代码 MUST 通过项目配置的 lint 与静态类型检查，零错误、零新增警告方可合入。
- 每个函数与模块 MUST 具有单一明确的职责；禁止提交注释掉的死代码与不可达分支。
- 公共接口（导出函数、组件 Props、API 契约）MUST 带有明确的类型定义与文档注释。
- 新增抽象、分层、框架依赖或超过三层的新结构 MUST 在 plan.md 的 Complexity Tracking
  表中论证必要性，并说明更简单的替代方案为何不可行。

### II. 测试标准（不可协商）

测试是"功能完成"定义的一部分，而非可选项。

- 测试先行 (TDD)：每个用户故事 MUST 先编写测试并确认其失败（红），再实现使其通过（绿），随后重构。
- 所有业务逻辑 MUST 有单元测试；对外契约（API、数据模型、组件接口）MUST 有契约测试；
  关键用户旅程 MUST 有集成测试。
- 新增代码的核心业务逻辑行覆盖率 MUST ≥ 80%；高风险路径（数据持久化、状态迁移、
  时间计算等不可逆操作）分支覆盖率 MUST ≥ 90%。
- 任何测试失败 MUST 阻断合入；禁止通过 skip、注释断言或降低断言强度使测试通过。

**理由**: TimePet 的核心价值在于时间数据的准确与状态一致，缺陷直接破坏用户信任，
因此测试纪律不可协商。

### III. 用户体验一致性

一致是可信的前提：相同操作在任何位置 MUST 表现完全相同。

- 所有界面 MUST 使用统一的设计令牌（色彩、字体、间距、圆角）与共享组件库，禁止硬编码样式值。
- 相同交互 MUST 在全应用产生相同反馈：加载态、空态、错误态、成功态遵循统一模式；
  错误提示 MUST 面向用户、可操作，禁止暴露原始异常堆栈。
- 文案、术语与数据展示格式（如时间、日期、计时显示）MUST 全应用统一；
  修改共享组件时 MUST 审查并同步更新全部使用方。
- 用户数据操作 MUST 具备明确的确认或撤销机制，防止误操作造成不可逆损失。

**理由**: 用户在跨场景、跨功能的使用中建立心智模型，不一致的反馈会显著提高学习成本并降低信任。

### IV. 性能要求

性能是显式预算，不是事后优化。

- 每个功能的 plan.md MUST 在 Performance Goals / Constraints 中定义可测量的性能预算
  （延迟、启动时间、内存、包体积等，按领域确定指标）。
- 用户交互 MUST 在 100ms 内给出可见反馈；阻塞主线程/UI 线程的同步操作 MUST 异步化或分片处理。
- 性能优化 MUST 以 profiling/基准测量数据为依据，禁止无证据的过早微优化。
- 合入前 MUST 验证未超出既定预算；性能回归 MUST 与功能回归同等对待，超预算即视为不达标。

**理由**: 响应迟缓直接摧毁交互体验，事后补优化的成本远高于设计期的预算约束。

## 质量门禁

- CI 门禁：lint、静态类型检查、全部测试、覆盖率阈值、性能预算验证 MUST 全部通过方可合入主分支。
- 任何豁免（跳过的测试、放宽的阈值）MUST 在 PR 描述中记录原因与责任，并跟踪关闭。
- 违反核心原则的复杂度 MUST 在 plan.md Complexity Tracking 中记录并论证。
- 性能预算与 UX 一致性的验证方法 MUST 在对应功能的 quickstart.md 中可复现。

## 开发工作流

- 遵循 Spec Kit 流程：`/speckit.specify` → `/speckit.clarify` → `/speckit.plan` →
  `/speckit.tasks` → `/speckit.analyze` → `/speckit.implement`。
- plan.md 的 Constitution Check MUST 逐项核对四项核心原则并给出证据。
- 任务分解 MUST 将测试任务置于对应实现任务之前（原则 II）；Polish 阶段 MUST 包含
  性能预算验证与 UX 一致性走查（原则 III、IV）。
- 代码评审 MUST 按四项原则逐条检查；发现的问题按 `/speckit.analyze` 的严重级别处理，
  宪法冲突一律为 CRITICAL。

## Governance

- 本宪法 MUST 覆盖（supersede）所有其他工程实践与约定；文档、代码与宪法冲突时以宪法为准。
- 修订流程：提出变更 → 文档化理由 → 讨论批准 → 制定迁移计划 → 更新本文件及所有
  受影响模板 → 方可实施。
- 版本策略：MAJOR = 删除原则或不兼容重定义；MINOR = 新增原则或实质性扩展既有指引；
  PATCH = 措辞澄清与非语义修正。
- 所有 PR 与评审 MUST 验证宪法合规；无法满足的原则 MUST 显式记录并进入 Complexity
  Tracking，禁止静默偏离。

**Version**: 1.0.0 | **Ratified**: 2026-11-06 | **Last Amended**: 2026-11-06

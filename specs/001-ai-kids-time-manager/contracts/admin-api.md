# 契约：管理前端 ↔ 管理后端（admin-api）

**Date**: 2026-11-06 | Base URL: `http://<server>:8200/admin/api`

鉴权（FR-019）：除 `POST /auth/login` 外全部要求 `Authorization: Bearer <JWT>`；会话有效期 1 天、密码强度中等（≥8 位含大小写与数字）、登录失败不锁定（仅记录失败日志，CHK032）；错误统一 `{code, msg}`（管理端 msg 面向家长/管理员）。写操作使对应配置版本递增并触发 sync-api 下发。

## 认证

| 方法 | 路径 | 请求 | 响应 data |
|------|------|------|-----------|
| POST | `/auth/login` | `{username, password}` | `{access_token, role}` |
| GET | `/auth/me` | — | `{username, role}` |

## 用户管理（FR-020，≤2，FR-001）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/users` | 列表（含积分/等级/当日用量摘要） |
| PUT | `/users/{id}` | 修改档案/wake_word（家长录入 2–4 个汉字、不限字表，仅校验长度与两用户互异并返回相近提示结果，无静态阈值；CHK033） |

## 唤醒词评估（FR-030，CHK033）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/wake-attempts?user_id&from&to&page` | 唤起记录明细（matched_phrase/outcome/utterance_text 脱敏；outcome ∈ success/no_match/false_accept/ambiguous），供误唤醒/漏唤醒核查 |
| GET | `/wake-attempts/stats?user_id&from&to` | 按用户当前唤醒词聚合误唤醒率/漏唤醒率与趋势，供管理员调整唤起词（基于真实唤起记录，不依赖预制词汇库） |

## 数据管理（FR-020）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET / PUT | `/tasks`、`/tasks/{id}` | 查询/修正任务（支持按用户/状态/日期筛选） |
| GET / POST / PUT / DELETE | `/alarms` | 闹钟管理 |
| GET | `/points/records?user_id&from&to` | 积分流水 |
| POST | `/points/records/adjust` | `{user_id, delta(负数为扣分，reason 必填), note}` 管理员扣分/修正（`admin_adjust`，记录操作人与原因；设备端只增不减） |
| GET / PUT | `/points/rules` | 积分规则（任务时长→分值映射表、参与分参数；不设难度维度，CHK036） |
| GET / PUT | `/usage-limits/{user_id}` | 每日聊天限额（FR-027） |
| GET / PUT | `/users/{id}/reminder-windows` | 每日过期任务提醒时段（默认中午/晚上两段，FR-029） |
| GET | `/tasks/overdue-stats?user_id&from&to` | 过期未完成任务数量与提醒次数统计（FR-029） |

## LLM 记录与评估（FR-021/FR-028/FR-031）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/llm/records?user_id&from&to&capability&page` | 分页明细（含 safety_verdict、延迟、用量） |
| POST | `/llm/records/{id}/evaluation` | `{rating: good\|bad, category, note}` |
| POST | `/llm/records/{id}/to-testcase` | 将标注记录沉淀为回归测试样例（FR-028） |
| GET / POST / PUT | `/llm/eval/testcases` | 测试样例管理（能力/类别/判定标准/启停） |
| POST | `/llm/eval/runs` | `{testcase_ids? \| capability?}` 管理员手动确认执行评估（异步，返回 run_id，不自动触发） |
| GET | `/llm/eval/runs`、`/llm/eval/runs/{id}/results` | 执行记录与结果明细（通过率、token 用量、中断续跑） |
| GET / POST | `/llm/prompts`、`/llm/prompts/{scope}/activate` | 提示词版本列表/新增（可关联 eval_run）/激活下发（FR-031） |
| GET | `/llm/prompts/compare?scope&v1&v2` | 前后版本内容与各自评估结果对比 |

## Provider 配置（FR-036，CHK034）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST / PUT | `/llm/providers` | LLM 服务配置（openai_compatible base_url/model/api_key，api_key 加密存储、仅 admin 可读写） |
| GET / POST / PUT | `/search/providers` | 检索服务配置（bing/tavily 等，含 api_key 与域名白名单） |
| GET / PUT | `/llm/scene-routes` | 场景→模型路由（chat/qa/search_summary/task_split/intent 分别绑定配置与模型，如意图理解轻量模型、知识问答大模型） |

## 界面 / 主题 / 组件注册（FR-022，US5）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST / PUT | `/ui/schema` | UI schema 版本管理：四种 `mode×layout` 布局、panel/实例编辑、transitions（按 mode 键）规则；激活指定版本；版本列表含 `origin`(admin/device_upgrade) 与 `parent_version`，设备升级派生版本只读展示并可由管理端置为激活 |
| POST | `/ui/schema/validate` | 校验模型：四组合齐全、(user,component) 实例 id 唯一、每用户至多 1 pet/1 countdown、组件 `panels` 白名单、background 三选一、bounds 基于 panel 且不越界 |
| GET / POST / PUT | `/ui/themes` | 多主题令牌集（colors/font/spacing/sizes/countdown 阈值）；生效主题由 UI schema `themes` 引用决定（无独立 active） |
| GET / POST / PUT | `/ui/components` | 组件注册：id/key/name/label/level(≥1，1 最小、可无限扩展)/points/path/panels/version/启停；宠物按 key+level 多版本注册，其余单版本 |

## 同步与运维

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/sync/status` | 设备同步水位（各实体最后同步时间、失败队列计数） |
| GET | `/healthz` | 健康检查 |

# 契约：设备后端 ↔ 管理后端（sync-api）

**Date**: 2026-11-06 | Base URL: `http://<server>:8200/sync`

双向同步（research.md D7）：上行 = 设备 → 管理（用户数据）；下发 = 管理 → 设备（配置）。权威矩阵与冲突裁决见 `data-model.md`。

鉴权：`X-Device-Token`（设备长期令牌）。幂等：`X-Idempotency-Key = {entity_type}/{entity_id}/{updated_at}`，重复投递返回首次结果。

## 上行（设备 → 管理）

| 方法 | 路径 | 请求 | 响应 |
|------|------|------|------|
| POST | `/sync/upsert` | `{items: [{entity_type, entity_id, op: upsert\|delete, payload, updated_at}]}`（批量 ≤100） | `{accepted: [entity_id...], rejected: [{entity_id, reason}]}` |
| POST | `/sync/ack` | `{device_record_ids: [...]}` | `{ok: true}`（LLM 记录送达回执；评估结果不回写设备） |

上行实体类型：`task` / `countdown`（含 `pomodoro_session_id`/`phase`）/ `pomodoro` / `points_record` / `memory` / `llm_record` / `wake_attempt`（唤起记录 `outcome`，供管理端评估误唤醒/漏唤醒，FR-030）/ `usage_usage`（当日用量计数）/ `user_points`（points_total/level）/ `ui_schema`（升级派生版本 `origin=device_upgrade` + `parent_version`，FR-015）。

## 下发（管理 → 设备）

| 方法 | 路径 | 请求 | 响应 |
|------|------|------|------|
| GET | `/sync/pull?since_version=N` | 头：X-Device-Token | 200：`{version, users[], usage_limits[], ui: {schema, theme, components[]}, points_rules, pomodoro_config, providers: {llm[], search[]}, scene_routes[]}`；304：无增量 |

下发实体类型：`user_profile`（含 wake_word，家长录入文本）/ `usage_limit` / `ui_schema`（definition 含四种 `mode×layout` 布局与 transitions，FR-018/FR-038）/ `theme`（tokens：colors/font/spacing/sizes，多主题集合）/ `component`（id/key/name/label/level/points/path/panels/version，FR-015/FR-022）/ `provider_config`（LLM/检索服务配置，api_key 以加密引用下发）/ `scene_model_route`（场景→模型路由，FR-036）/ `points_rule` / `safety_filter`（过滤词库与严格度，安全类负面评估更新后自动生效）/ `prompt_version`（激活的提示词版本，FR-031）。

## 行为规则

- 设备联网恢复时：先 `POST /sync/upsert` 清空 SyncQueue（指数退避重试 failed 项），再 `GET /sync/pull?since_version=本地版本`。
- 管理端任意配置写操作使全局 `version` +1；设备轮询周期 60s，另有管理端写操作后的即时推送（SSE `/sync/notify`，可选增强）。
- `rejected` 项保留在设备 SyncQueue 中标记 failed 并计数，达到上限（默认 20 次）进入死信状态并在 `/admin/api/sync/status` 可见。
- 冲突：按权威矩阵裁决——权威方字段优先，非权威方字段 `updated_at` LWW；`llm_record` 仅上行，`evaluation` 仅存管理端。
- 重连同步对儿童静默（CHK023）：不阻塞、不打断设备本地使用；多日离线的批量积压在后台完成，冲突自动裁决无需用户感知；配置以最新激活版本为准。
- 上行部分失败一致性（CHK024）：`accepted` 项出队、`rejected` 项仅重试上行（指数退避→死信）；设备本地数据不回滚（设备为权威方），本地读写不受同步状态影响；积分写入以本地事务为准并以幂等键防重复入账。
- LlmRecord 上行含 `safety_verdict` 与延迟/用量，供管理端评估与规则调优（FR-021）。

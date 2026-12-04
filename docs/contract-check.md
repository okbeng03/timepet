# 契约一致性核对（T144）

> 方法：将 `specs/001-ai-kids-time-manager/contracts/` 三份契约与路由注册静态比对；未做线上流量录制。

## 设备端 `device-api.md`

| 契约组 | 实现位置 | 结论 |
|--------|----------|------|
| `/api/state`、`/api/tasks` 系列、`/api/alarms`、`/api/pomodoro` | `device-backend/src/app/api/` | 通过（既有契约测试覆盖） |
| `/api/chat` SSE + `safety_verdict` + `chat_limit_reached` | `api/chat.py` | 通过（`tests/contract/test_chat.py`） |
| `GET /api/ui-schema` + 占位错误上报 | `api/ui_schema.py` | 通过（`tests/contract/test_ui_schema.py`） |
| WS `/ws`：points / pet_state / voice_text / schema_changed / theme_changed / chat_limit | `services/realtime.py`、`ui_config.py`、`api/chat.py` | 通过（契约测试逐事件断言） |

## 管理端 `admin-api.md`

| 契约组 | 实现位置 | 结论 |
|--------|----------|------|
| auth / users / wake-attempts 统计 | `admin-backend/src/app/api/auth.py`、`users.py`、`data.py` | 通过 |
| data / points / adjust / usage-limits | `api/data.py` | 通过 |
| llm-records / eval / annotate / prompts | `api/llm_records.py`、`llm_eval.py`、`prompts.py` | 通过 |
| providers / scene-routes / ui schema/themes/components | `api/providers.py`、`ui_admin.py` | 通过 |
| `GET /admin/api/sync/status` | `api/sync.py` | 通过 |

## 同步 `sync-api.md`

| 端点 | 实现 | 结论 |
|------|------|------|
| `POST /sync/upsert` | `admin-backend/src/app/api/sync.py` | 通过（幂等、死信） |
| `POST /sync/ack` | 同上 | 通过 |
| `GET /sync/pull` | 同上；`device-backend/services/sync_queue.py` 消费 | 通过（含 304/失败回退分支测试） |

## 已知偏差

- quickstart S0 写有「无调试面板残留」，但当前按用户明确要求保留 `device-frontend/src/dev/debug_panel.tsx` 与 `App.tsx` 挂载（T041 未执行）。这是**有意的流程偏差**，见 `docs/release-notes.md`。
- `sync` 配置字段 `points_rules` / `pomodoro_config` 在 pull 中仍返回空对象；对应规则目前由设备端种子与本地实现承载，后续如需后台可调需补模型与下发。

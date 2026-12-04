# 安全加固复核（T142）

> 静态复核 + 现有测试证据；不是渗透测试报告。

| 检查项 | 结论 | 证据 / 备注 |
|--------|------|-------------|
| api_key 加密存储 | 通过 | 管理端 `api/providers.py` 使用 Fernet（`cryptography>=44`），密钥由 `jwt_secret` SHA-256 派生；写入 `api_key_ref`；响应 `_public()` 不含密钥字段 |
| 设备端密钥不明文落日志 | 通过 | `harness/providers.py` 仅作为 Bearer header 传入 `httpx`，`logger` 不打印密钥 |
| JWT / 密码 | 部分通过 | bcrypt 哈希 + 1 天 JWT；测试环境 `jwt_secret` 仅 23 字节，PyJWT 告警 `InsecureKeyLengthWarning`，生产需 ≥32 字节 |
| 角色隔离 | 通过 | Provider 写操作 `require_super_admin`；普通管理员与超级管理员测试通过 |
| blocked 不下发前端 | 通过 | `harness/safety.py` 拦截后返回固定正向话术，不回显原始内容；契约测试断言 |
| 音频不上行 | 通过 | `services/audio_retention.py` 的 `pending_uploads()` 恒为空；同步钩子仅包含判定元数据（`outcome`/`matched_phrase`），不含音频内容 |
| 录音 7 天滚动删除 | 通过 | `cleanup()` 按 mtime 删除超过 7 天的 `*.wav`，2 项单测通过 |
| 管理端 UI schema 校验 | 通过 | `api/ui_admin.py` 校验四组合、viewport、panel、date/time 数量；非法配置返回 409 |

## 遗留风险

- 生产部署必须注入长度 ≥32 字节的 `JWT_SECRET`（当前 `.env.example` 仅示例值）。
- Fernet 主密钥复用 JWT secret，理想方案应使用独立 KMS 托管密钥并支持轮换。
- 未做网络层 TLS/设备认证审计；`X-Device-Token` 为静态令牌，建议生产启用双向认证或轮换。

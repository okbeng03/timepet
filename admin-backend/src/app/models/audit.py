"""审计日志模型（定义在共享核心，由管理端维护使用）。"""

from timepet_core.audit import AuditLog, record_audit

__all__ = ["AuditLog", "record_audit"]

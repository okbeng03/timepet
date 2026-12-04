"""全局配置版本服务：配置写操作使版本单调递增。"""

from sqlalchemy.orm import Session

from app.models.version import GLOBAL_VERSION_KEY, GlobalVersion


def current_version(db: Session) -> int:
    row = db.get(GlobalVersion, GLOBAL_VERSION_KEY)
    return int(row.version) if row is not None else 0


def bump_version(db: Session) -> int:
    """版本 +1 并提交，返回新版本号。"""

    row = db.get(GlobalVersion, GLOBAL_VERSION_KEY)
    if row is None:
        row = GlobalVersion(key=GLOBAL_VERSION_KEY, version=1)
        db.add(row)
    else:
        row.version = int(row.version) + 1
    db.commit()
    return int(row.version)

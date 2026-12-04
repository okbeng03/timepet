"""用户仓储：≤2 个用户、唤醒词校验与互异（FR-001）。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationError
from app.models.user import DEFAULT_AVATAR_REF, User
from app.voice.wakeword import validate_wake_word

MAX_USERS = 2
NAME_MAX_LENGTH = 20


def list_users(db: Session) -> list[User]:
    """按创建顺序返回用户（single/dual 判定与界面展示依赖顺序）。"""

    return list(
        db.execute(
            select(User).where(User.active.is_(True)).order_by(User.created_at, User.id)
        ).scalars()
    )


def get_user(db: Session, user_id: str) -> User | None:
    return db.get(User, user_id)


def create_user(
    db: Session,
    *,
    name: str,
    wake_word: str,
    avatar_ref: str = DEFAULT_AVATAR_REF,
) -> User:
    """新增用户：校验数量上限、唤醒词长度与互异。"""

    active_users = list_users(db)
    if len(active_users) >= MAX_USERS:
        raise ConflictError("现在只能有两个小朋友哦")

    trimmed_name = name.strip()
    if not 1 <= len(trimmed_name) <= NAME_MAX_LENGTH:
        raise ValidationError("名字要 1 到 20 个字哦")

    word = validate_wake_word(wake_word)
    all_users = list(db.execute(select(User)).scalars())
    if any(user.wake_word == word for user in all_users):
        raise ValidationError("两个小朋友的唤醒词要不一样哦")

    user = User(name=trimmed_name, wake_word=word, avatar_ref=avatar_ref)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_wake_word(db: Session, user_id: str, wake_word: str) -> User:
    """家长修改唤醒词：同样校验长度与互异。"""

    user = db.get(User, user_id)
    if user is None:
        raise ValidationError("没有找到这个小朋友")

    word = validate_wake_word(wake_word)
    if db.execute(select(User).where(User.wake_word == word, User.id != user_id)).first():
        raise ValidationError("两个小朋友的唤醒词要不一样哦")

    user.wake_word = word
    db.commit()
    db.refresh(user)
    return user


def mask_wake_word(wake_word: str) -> str:
    """唤醒词脱敏：仅保留首字（管理端/前端展示用）。"""

    if not wake_word:
        return ""
    return wake_word[0] + "＊" * (len(wake_word) - 1)

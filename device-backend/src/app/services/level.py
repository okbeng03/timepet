"""宠物等级推导（FR-015）：积分阈值 → level → 分级组件 id。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User

LEVEL_THRESHOLDS: dict[int, int] = {1: 0, 2: 50, 3: 150, 4: 300, 5: 600}
PET_COMPONENTS: dict[int, str] = {
    1: "pet",
    2: "pet-l2",
    3: "pet-l3",
    4: "pet-l4",
    5: "pet-l5",
}


def level_for_points(points_total: int, thresholds: dict[int, int] | None = None) -> int:
    """取满足 `points ≤ 积分` 的最大等级；threshold 可后台覆盖。"""

    source = LEVEL_THRESHOLDS if thresholds is None else thresholds
    level = 1
    for candidate, threshold in sorted(source.items()):
        if points_total >= threshold:
            level = max(level, candidate)
    return level


def pet_component_for_level(level: int, components: dict[int, str] | None = None) -> str:
    """解析该等级的分级宠物组件 id；未登记等级按 `pet-l{n}` 约定。"""

    source = PET_COMPONENTS if components is None else components
    return source.get(level, f"pet-l{level}")


def user_key_for(db: Session, user_id: str) -> str:
    """后端 UUID → 界面 user1/user2（按创建顺序，至多两用户）。"""

    users = list(db.execute(select(User).order_by(User.created_at, User.id)).scalars())
    for index, user in enumerate(users):
        if user.id == user_id:
            return f"user{index + 1}"
    return "user1"

"""unknown 兜底路由（T153）：本地未命中转 harness 场景路由。"""

from app.harness.routing import route_unknown, scene_for_capability
from app.voice.intent import UNKNOWN_REPLY, route


def test_unknown_routes_to_capability() -> None:
    assert route_unknown("今天天气怎么样") == "search"
    assert route_unknown("为什么月亮会跟着我") == "qa"
    assert route_unknown("我有点无聊") == "chat"


def test_unknown_capability_uses_chat_scene() -> None:
    capability = route_unknown(UNKNOWN_REPLY)
    assert scene_for_capability(capability) == "chat"


def test_known_local_intent_is_not_routed_to_cloud() -> None:
    intent = route("现在几点了")
    assert intent.name == "time_query"

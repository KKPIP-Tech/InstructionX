"""Provider 实例 ID 和排序规则，新旧编辑入口共用。"""

from collections.abc import Mapping, Set
from uuid import uuid4

from .config import ProviderConfig

INSTANCE_ID_SUFFIX_LENGTH = 8
CUSTOM_INSTANCE_ID_PREFIX = "custom"


def generate_instance_id(preset_id: str | None, existing_ids: Set[str]) -> str:
    """首个预设实例使用原预设 ID。重复预设和自定义实例生成不冲突的短码。"""
    if preset_id and preset_id not in existing_ids:
        return preset_id
    prefix = preset_id or CUSTOM_INSTANCE_ID_PREFIX
    while True:
        candidate = f"{prefix}-{uuid4().hex[:INSTANCE_ID_SUFFIX_LENGTH]}"
        if candidate not in existing_ids:
            return candidate


def next_order(providers: Mapping[str, ProviderConfig]) -> int:
    """返回实例映射的下一排序权重，空集合从 0 开始。"""
    return max((entry.order for entry in providers.values()), default=-1) + 1

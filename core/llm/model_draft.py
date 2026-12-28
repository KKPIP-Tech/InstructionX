"""Provider 编辑期间的三路模型合并、覆写和默认模型选择。"""

from copy import deepcopy
from enum import Enum, auto
from typing import Any

from .catalog import PRESET_MODELS
from .config import ProviderConfig
from .model_schema import (
    CAPABILITY_EMBEDDING, CAPABILITY_RERANK, merge_model_entries, normalize_model_entry,
)

_CUSTOM_MODELS = "custom_models"
ModelEntry = dict[str, Any]


class ModelSource(Enum):
    """草稿正在展示的远端模型来源，用于只在来源变化时刷新列表。"""

    NONE = auto()
    SAVED = auto()
    PENDING = auto()


def _entries(raw: object) -> list[ModelEntry]:
    """过滤不完整的缓存项，支持普通列表与带时间戳的缓存信封。"""
    if isinstance(raw, dict):
        raw = raw.get("models")
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict) and isinstance(item.get("id"), str)]


class ModelDraft:
    """仅更改草稿内的模型配置。预设、缓存及远程列表均不被就地修改。"""

    def __init__(self, config: ProviderConfig, cached: object):
        self._config = config
        self._presets = PRESET_MODELS.get(config.preset_id or "", [])
        self._original_source = self._source
        self._cached = deepcopy(_entries(cached))
        self._pending: list[ModelEntry] | None = None
        self._pending_source: tuple[str, str] | None = None

    @property
    def _source(self) -> tuple[str, str]:
        """不同凭据能看到的模型可能不同。来源只在内存比较，不写入缓存。"""
        return self._config.base_url, self._config.api_key

    @property
    def source(self) -> ModelSource:
        """向界面提供是否需要更新的状态，不向界面传递凭据。"""
        if self.pending is not None:
            return ModelSource.PENDING
        if self._cached and self._source == self._original_source:
            return ModelSource.SAVED
        return ModelSource.NONE

    @property
    def pending(self) -> list[ModelEntry] | None:
        """返回当前地址和凭据对应的显式拉取结果，拒绝保存其他账号的列表。"""
        return self._pending if self._pending_source == self._source else None

    def stage_fetched(self, models: list[ModelEntry]) -> None:
        """将本次获取的模型保存在草稿，改换地址后不复用。"""
        self._pending = deepcopy(_entries(models))
        self._pending_source = self._source

    @property
    def _fetched(self) -> list[ModelEntry]:
        if self.pending is not None:
            return self.pending
        return self._cached if self.source == ModelSource.SAVED else []

    def entries(self, *, include_hidden: bool = False) -> list[ModelEntry]:
        """按实例覆写优先级返回规范化模型列表。可选择包含已隐藏项。"""
        custom = _entries(self._config.extra.get(_CUSTOM_MODELS))
        merged = merge_model_entries(self._presets, self._fetched, custom)
        return [row for row in merged if include_hidden or not row.get("hidden")]

    def default_ids(self, *, embedding: bool = False) -> list[str]:
        """提供当前可选的聊天或嵌入模型 ID，不把重排序模型当作聊天模型。"""
        result = []
        for entry in self.entries():
            if not entry.get("enabled", True):
                continue
            capabilities = entry.get("capabilities") or []
            if (CAPABILITY_EMBEDDING in capabilities) != embedding:
                continue
            if not embedding and CAPABILITY_RERANK in capabilities:
                continue
            result.append(entry["id"])
        return result

    def is_catalog_model(self, model_id: str) -> bool:
        """判断指定 ID 是否来自预设或已拉取列表。"""
        return any(row.get("id") == model_id for row in (*self._presets, *self._fetched))

    def differences(self, remote: list[ModelEntry]) -> tuple[dict[str, ModelEntry], list[str]]:
        """比较远端可添加条目和仅本地可见的 ID。主动隐藏的模型不自动恢复。"""
        local = {row["id"]: row for row in self.entries(include_hidden=True)}
        fetched = {row["id"]: row for row in _entries(remote) if row["id"]}
        additions = {key: row for key, row in fetched.items() if key not in local}
        missing = [key for key in local if key not in fetched and not local[key].get("hidden")]
        return additions, missing

    def _remove_override(self, model_id: str) -> None:
        """仅移除匹配 ID 的用户记录，保留其他模型及其扩展字段。"""
        previous = self._config.extra.get(_CUSTOM_MODELS) or []
        if not isinstance(previous, list):
            raise ValueError("模型覆盖列表格式不正确")
        self._config.extra[_CUSTOM_MODELS] = [
            row for row in previous if not isinstance(row, dict) or row.get("id") != model_id
        ]

    def put(self, data: ModelEntry) -> None:
        """新增模型或覆写指定字段。缺失 ID 抛出 ValueError，未编辑的扩展键保持原值。"""
        model_id = str(data.get("id") or "").strip()
        if not model_id:
            raise ValueError("模型 ID 不能为空")
        previous = next((row for row in self.entries(include_hidden=True) if row["id"] == model_id), {})
        updated = normalize_model_entry({**previous, **deepcopy(data), "id": model_id})
        self._remove_override(model_id)
        self._config.extra[_CUSTOM_MODELS].append(updated)
        if updated.get("hidden") or not updated.get("enabled", True):
            self._clear_default(model_id)

    def remove(self, model_id: str) -> None:
        """目录模型设置隐藏标记，自定义新增项仅移除本地记录。"""
        if self.is_catalog_model(model_id):
            self.put({"id": model_id, "hidden": True})
        else:
            self._remove_override(model_id)
            self._clear_default(model_id)

    def _clear_default(self, model_id: str) -> None:
        """仅在显式移除或停用时清除指向该模型的默认项，保留其他历史选择。"""
        if self._config.chat_model == model_id:
            self._config.chat_model = ""
        if self._config.embedding_model == model_id:
            self._config.embedding_model = ""

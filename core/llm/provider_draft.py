"""Provider 设置的本地编辑会话。清除、替换凭据及模型改动均需显式提交。"""

from copy import deepcopy
from enum import Enum, auto
from urllib.parse import urlsplit

from .catalog import CUSTOM_ADAPTER, ProviderPreset, get_provider_preset
from .config import LLMConfig, ProviderConfig
from .instances import generate_instance_id, next_order
from .model_draft import ModelDraft

_HTTP_PORT = 80
_HTTPS_PORT = 443
_DEFAULT_PORTS = {"http": _HTTP_PORT, "https": _HTTPS_PORT}
Origin = tuple[str, str, int]


class DraftIssue(Enum):
    """供界面定位到具体输入项的校验结果，不携带密钥或地址原文。"""

    NAME = auto()
    ADDRESS = auto()
    KEY = auto()
    REENTER = auto()
    UNSUPPORTED = auto()


class DraftValidationError(ValueError):
    """草稿未通过保存或请求前校验，issue 用于本地化提示。"""

    def __init__(self, issue: DraftIssue):
        super().__init__(issue.name)
        self.issue = issue


def _origin(address: str) -> Origin | None:
    """校验基础地址并按协议、主机、有效端口比较凭据归属。"""
    if not address or any(char in address for char in "\\?#"):
        return None
    if not address.isprintable() or any(char.isspace() for char in address):
        return None
    try:
        url = urlsplit(address)
        if url.scheme not in _DEFAULT_PORTS or not url.hostname:
            return None
        if url.username is not None or url.password is not None or url.query or url.fragment:
            return None
        port = url.port if url.port is not None else _DEFAULT_PORTS[url.scheme]
        if not port:
            return None
        return url.scheme, url.hostname, port
    except ValueError:
        return None


def requires_key(config: ProviderConfig) -> bool:
    """内置预设遵循目录认证要求，自定义兼容服务支持无密钥本地端点。"""
    preset = get_provider_preset(config.preset_id or "")
    return not preset.auth_optional if preset else config.adapter != CUSTOM_ADAPTER


def is_configured(config: ProviderConfig) -> bool:
    """检查已保存的名称、有效地址和必要凭据。该结果不代表网络可达。"""
    preset = get_provider_preset(config.preset_id or "")
    address = config.base_url.strip() or (preset.default_base_url if preset else "")
    if not config.name.strip() or not _origin(address):
        return False
    return not requires_key(config) or bool(config.api_key.strip())


class ProviderDraft:
    """从配置快照创建可丢弃的编辑副本。保存或删除时按单个实例检查冲突。"""

    def __init__(self, store: LLMConfig, instance_id: str, config: ProviderConfig, *, new: bool):
        self._store = store
        self.instance_id = instance_id
        self.is_new = new
        self._original = deepcopy(config)
        self.config = deepcopy(config)
        self._original_origin = _origin(self.address)
        self._key_origin = self._original_origin
        cached = None if new else store.load_models_cache(instance_id)
        self.models = ModelDraft(self.config, cached)

    @classmethod
    def create(cls, store: LLMConfig, preset: ProviderPreset | None) -> "ProviderDraft":
        """由预设或自定义模板创建未落盘的实例，沿用现有 ID 及顺序约定。"""
        existing = store.get_all_providers()
        preset_id = preset.preset_id if preset else None
        instance_id = generate_instance_id(preset_id, existing.keys())
        config = ProviderConfig(
            name=preset.display_name if preset else "",
            preset_id=preset_id,
            adapter=preset.adapter if preset else CUSTOM_ADAPTER,
            base_url=preset.default_base_url if preset else "",
            order=next_order(existing),
        )
        return cls(store, instance_id, config, new=True)

    @classmethod
    def edit(cls, store: LLMConfig, instance_id: str) -> "ProviderDraft":
        """读取现有实例，实例已删除时抛出 KeyError。"""
        config = store.get_provider(instance_id)
        if config is None:
            raise KeyError(instance_id)
        return cls(store, instance_id, config, new=False)

    @property
    def dirty(self) -> bool:
        """判断用户是否更改了配置或待保存的模型列表。"""
        return self.models.pending is not None or self.config.to_dict() != self._original.to_dict()

    @property
    def preset(self) -> ProviderPreset | None:
        """按实例关联的目录 ID 返回预设，未知或自定义服务返回 None。"""
        return get_provider_preset(self.config.preset_id or "")

    @property
    def address(self) -> str:
        """取实例的有效地址。空地址仅在已知预设下可以回退。"""
        return self.config.base_url.strip() or (self.preset.default_base_url if self.preset else "")

    @property
    def has_saved_key(self) -> bool:
        """只向界面提供是否有原密钥，避免将密钥填入输入控件。"""
        return bool(self._original.api_key)

    def set_key(self, value: str | None) -> None:
        """None 保留原密钥，空串明确清除，其余输入绑定到当前地址来源。"""
        if value is None:
            self.config.api_key = self._original.api_key
            self._key_origin = self._original_origin
        else:
            self.config.api_key = value.strip()
            self._key_origin = _origin(self.address)

    def _validate_connection(self) -> None:
        """保存和检测共用同一校验。跨来源必须重新输入或清除密钥。"""
        origin = _origin(self.address)
        if origin is None:
            raise DraftValidationError(DraftIssue.ADDRESS)
        if self.config.api_key and self._key_origin != origin:
            raise DraftValidationError(DraftIssue.REENTER)
        if any(char in self.config.api_key for char in "\r\n"):
            raise DraftValidationError(DraftIssue.KEY)

    def request_snapshot(self) -> ProviderConfig:
        """返回与后续编辑隔离的请求副本，缺少必填密钥或无模型接口时拒绝请求。"""
        if self.preset and not self.preset.models_endpoint_path:
            raise DraftValidationError(DraftIssue.UNSUPPORTED)
        return self.connection_snapshot()

    def connection_snapshot(self) -> ProviderConfig:
        """复制已校验的连接参数，供显式模型检查使用，无需厂商提供模型列表接口。"""
        self._validate_connection()
        if requires_key(self.config) and not self.config.api_key:
            raise DraftValidationError(DraftIssue.KEY)
        snapshot = deepcopy(self.config)
        snapshot.base_url = self.address
        snapshot.adapter = snapshot.adapter or self.instance_id
        return snapshot

    def save(self) -> bool:
        """保存当前配置，返回缓存是否正常。校验错误、写入失败或冲突向调用者抛出。"""
        if not self.config.name.strip():
            raise DraftValidationError(DraftIssue.NAME)
        self._validate_connection()
        candidate = deepcopy(self.config)
        candidate.name = candidate.name.strip()
        candidate.base_url = self.address
        return self._store.commit_provider(
            self.instance_id, None if self.is_new else self._original, candidate,
            fetched=self.models.pending,
        )

    def delete(self) -> bool:
        """按快照删除已保存实例。新建草稿不可删除，未提交的修改不落盘。"""
        if self.is_new:
            raise ValueError("未保存的草稿只能取消")
        return self._store.commit_provider(self.instance_id, self._original, None)

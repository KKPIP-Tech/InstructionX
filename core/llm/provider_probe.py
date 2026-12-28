"""用一次性适配器检测编辑中的模型接口，不修改生效配置或共享连接。"""

from dataclasses import dataclass
from enum import Enum, auto
from time import perf_counter

import requests

from utils.logging_tools import LoggerManager, get_name

from .config import ProviderConfig
from .exceptions import AuthenticationError
from .llm_provider import MODEL_PROBE_MAX_TOKENS, MODEL_PROBE_TEMPERATURE, MODEL_PROBE_TEXT
from .model_draft import ModelEntry
from .model_schema import CAPABILITY_EMBEDDING
from .provider_interface import Message, ModelCheckResult
from .providers import get_adapter_class

_PROBE_TIMEOUT = 15
_CONNECT_TIMEOUT = 5
_MILLIS_PER_SECOND = 1000


class ProbeStatus(Enum):
    """有限的探测结果，避免将服务端响应、私有域名或密钥带回日志和界面。"""

    OK = auto()
    AUTH = auto()
    TIMEOUT = auto()
    UNSUPPORTED = auto()
    INVALID = auto()
    FAILED = auto()


@dataclass(frozen=True)
class ProbeResult:
    """一次真实模型接口的请求结果，失败时没有模型。"""

    status: ProbeStatus
    models: tuple[ModelEntry, ...] = ()


def probe_models(instance_id: str, snapshot: ProviderConfig) -> ProbeResult:
    """同步读取已验证快照的模型列表，须由后台执行。错误只公开分类。"""
    try:
        adapter = get_adapter_class(snapshot.adapter)
        if not adapter or not hasattr(adapter, "query_remote_models"):
            return ProbeResult(ProbeStatus.UNSUPPORTED)
        with adapter(_options(snapshot), provider_name=instance_id) as connection:
            models = connection.query_remote_models()
        return ProbeResult(ProbeStatus.OK, tuple(model.to_dict() for model in models))
    except AuthenticationError:
        status = ProbeStatus.AUTH
    except requests.Timeout:
        status = ProbeStatus.TIMEOUT
    except NotImplementedError:
        status = ProbeStatus.UNSUPPORTED
    except (TypeError, ValueError, KeyError, AttributeError):
        status = ProbeStatus.INVALID
    except Exception:
        # HTTP 异常常含请求 URL 或响应正文，禁止把原文写到框架日志或 UI。
        status = ProbeStatus.FAILED
    LoggerManager().warning(get_name(), f"提供商模型接口检测失败，类别={status.name}")
    return ProbeResult(status)


def probe_model(instance_id: str, snapshot: ProviderConfig, entry: ModelEntry) -> ModelCheckResult:
    """在一次性连接上发送最小对话或嵌入请求，不启动或刷新其他实例。"""
    start = perf_counter()
    try:
        adapter = get_adapter_class(snapshot.adapter)
        if not adapter or not hasattr(adapter, "restrict_probe_requests"):
            return ModelCheckResult(False, None, None, skipped=True)
        with adapter(_options(snapshot), provider_name=instance_id) as connection:
            connection.restrict_probe_requests()
            if CAPABILITY_EMBEDDING in (entry.get("capabilities") or []):
                connection.embed([MODEL_PROBE_TEXT], model=entry["id"])
            else:
                connection.chat(
                    [Message(role="user", content=MODEL_PROBE_TEXT)], model=entry["id"],
                    max_tokens=MODEL_PROBE_MAX_TOKENS, temperature=MODEL_PROBE_TEMPERATURE,
                )
    except Exception as exc:
        # 该路径直接使用厂商响应，禁止将服务端正文及私有地址回显到控件或日志。
        reason = type(exc).__name__
        LoggerManager().warning(get_name(), f"草稿模型检查失败，类别={reason}")
        return ModelCheckResult(False, (perf_counter() - start) * _MILLIS_PER_SECOND, reason)
    return ModelCheckResult(True, (perf_counter() - start) * _MILLIS_PER_SECOND, None)


def _options(snapshot: ProviderConfig) -> dict:
    """限制单次连接和响应时间，沿用实例更短的用户超时。"""
    options = snapshot.to_dict()
    options["timeout"] = _bounded_timeout(options.get("timeout"), _PROBE_TIMEOUT)
    options["connect_timeout"] = _bounded_timeout(options.get("connect_timeout"), _CONNECT_TIMEOUT)
    return options


def _bounded_timeout(value: object, limit: int) -> float:
    """沿用更短的实例超时，避免将无界等待带入设置窗口的后台任务。"""
    if isinstance(value, (int, float)) and 0 < value < limit:
        return float(value)
    return limit

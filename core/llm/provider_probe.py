"""用一次性适配器检测编辑中的模型接口，不修改生效配置或共享连接。"""

from dataclasses import dataclass
from enum import Enum, auto

import requests

from utils.logging_tools import LoggerManager, get_name

from .config import ProviderConfig
from .exceptions import AuthenticationError
from .model_draft import ModelEntry
from .providers import get_adapter_class

_PROBE_TIMEOUT = 15
_CONNECT_TIMEOUT = 5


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
        options = snapshot.to_dict()
        options["timeout"] = _bounded_timeout(options.get("timeout"), _PROBE_TIMEOUT)
        options["connect_timeout"] = _bounded_timeout(options.get("connect_timeout"), _CONNECT_TIMEOUT)
        with adapter(options, provider_name=instance_id) as connection:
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


def _bounded_timeout(value: object, limit: int) -> float:
    """沿用更短的实例超时，避免将无界等待带入设置窗口的后台任务。"""
    if isinstance(value, (int, float)) and 0 < value < limit:
        return float(value)
    return limit

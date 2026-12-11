"""LLM 请求与 Attempt 的 SQLite 持久化。"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .request_types import LLMRequestAttempt, LLMRequestRecord, RequestStatus


REQUEST_STORAGE_SCHEMA_VERSION = 1
DEFAULT_REQUEST_DB_NAME = "llm_requests.db"
logger = logging.getLogger(__name__)


class RequestStorageError(Exception):
    """请求记录数据库初始化、迁移或写入失败。"""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS request_records (
    request_id TEXT PRIMARY KEY,
    operation TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    session_id TEXT,
    turn_id TEXT,
    first_token_at TEXT,
    completed_at TEXT,
    usage_json TEXT,
    config_snapshot_json TEXT NOT NULL,
    error_code TEXT,
    error_message TEXT,
    tool_call_count INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_request_started_at ON request_records(started_at);
CREATE INDEX IF NOT EXISTS idx_request_provider ON request_records(provider_id);
CREATE INDEX IF NOT EXISTS idx_request_session ON request_records(session_id);
CREATE INDEX IF NOT EXISTS idx_request_status ON request_records(status);
CREATE TABLE IF NOT EXISTS request_attempts (
    attempt_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    attempt_number INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    remote_request_id TEXT,
    error_code TEXT,
    error_message TEXT,
    usage_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(request_id) REFERENCES request_records(request_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_attempt_request ON request_attempts(request_id, attempt_number);
CREATE TABLE IF NOT EXISTS request_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_REQUEST_UPSERT = """
INSERT INTO request_records (
    request_id, operation, provider_id, model_id, status, started_at,
    session_id, turn_id, first_token_at, completed_at, usage_json,
    config_snapshot_json, error_code, error_message, tool_call_count, retry_count
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(request_id) DO UPDATE SET
    operation=excluded.operation,
    provider_id=excluded.provider_id,
    model_id=excluded.model_id,
    status=excluded.status,
    started_at=excluded.started_at,
    session_id=excluded.session_id,
    turn_id=excluded.turn_id,
    first_token_at=excluded.first_token_at,
    completed_at=excluded.completed_at,
    usage_json=excluded.usage_json,
    config_snapshot_json=excluded.config_snapshot_json,
    error_code=excluded.error_code,
    error_message=excluded.error_message,
    tool_call_count=excluded.tool_call_count,
    retry_count=excluded.retry_count
"""

_ATTEMPT_UPSERT = """
INSERT INTO request_attempts (
    attempt_id, request_id, attempt_number, status, started_at, completed_at,
    remote_request_id, error_code, error_message, usage_json
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(attempt_id) DO UPDATE SET
    request_id=excluded.request_id,
    attempt_number=excluded.attempt_number,
    status=excluded.status,
    started_at=excluded.started_at,
    completed_at=excluded.completed_at,
    remote_request_id=excluded.remote_request_id,
    error_code=excluded.error_code,
    error_message=excluded.error_message,
    usage_json=excluded.usage_json
"""


class RequestRecordStore:
    """以 SQLite WAL 保存逻辑 Request 与实际 Attempt。"""

    def __init__(self, data_dir: Optional[Path] = None, durable: bool = True) -> None:
        self._lock = threading.RLock()
        root = Path(data_dir) if data_dir is not None else self._default_data_dir()
        root.mkdir(parents=True, exist_ok=True)
        self.db_path = root / DEFAULT_REQUEST_DB_NAME
        self._conn = sqlite3.connect(
            str(self.db_path), check_same_thread=False, isolation_level=None
        )
        try:
            self._initialize(durable)
        except Exception as exc:
            self._conn.close()
            if isinstance(exc, RequestStorageError):
                raise
            raise RequestStorageError(f"请求数据库初始化失败: {exc}") from exc

    @staticmethod
    def _default_data_dir() -> Path:
        """返回项目默认 data 目录。"""
        return Path(__file__).resolve().parents[2] / "data"

    def _initialize(self, durable: bool) -> None:
        """创建表、索引和 WAL 设置。"""
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=" + ("FULL" if durable else "NORMAL"))
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)
        self._conn.execute(
            "INSERT OR REPLACE INTO request_metadata(key, value) VALUES('schema_version', ?)",
            (str(REQUEST_STORAGE_SCHEMA_VERSION),),
        )

    def record_request(self, record: LLMRequestRecord) -> None:
        """插入或更新一条逻辑 Request。"""
        values = self._request_values(record)
        self._execute(_REQUEST_UPSERT, values, "请求记录写入失败")

    def record_attempt(self, attempt: LLMRequestAttempt) -> None:
        """插入或更新一条实际 Attempt。"""
        values = self._attempt_values(attempt)
        self._execute(_ATTEMPT_UPSERT, values, "Attempt 记录写入失败")

    def _execute(self, statement: str, values: tuple, message: str) -> None:
        """在独立事务中执行一条写入。"""
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute(statement, values)
                self._conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback()
                raise RequestStorageError(f"{message}: {exc}") from exc

    def get_request(self, request_id: str) -> Optional[LLMRequestRecord]:
        """按 ID 读取逻辑 Request。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM request_records WHERE request_id = ?", (request_id,)
            ).fetchone()
            columns = self._columns("request_records")
        return self._request_from_row(dict(zip(columns, row))) if row else None

    def get_attempts(self, request_id: str) -> List[LLMRequestAttempt]:
        """读取某个 Request 的全部 Attempt。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM request_attempts WHERE request_id = "
                "? ORDER BY attempt_number", (request_id,)
            ).fetchall()
            columns = self._columns("request_attempts")
        return [self._attempt_from_row(dict(zip(columns, row))) for row in rows]

    def list_requests(
        self,
        provider_id: Optional[str] = None,
        status: Optional[RequestStatus] = None,
        session_id: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
        descending: bool = True,
    ) -> List[LLMRequestRecord]:
        """按常用维度分页读取 Request。"""
        where, parameters = self._request_filters(provider_id, status, session_id)
        order = "DESC" if descending else "ASC"
        query = "SELECT * FROM request_records" + where
        query += f" ORDER BY started_at {order}, rowid {order} LIMIT ? OFFSET ?"
        parameters.extend([limit if limit is not None else -1, max(offset, 0)])
        with self._lock:
            rows = self._conn.execute(query, parameters).fetchall()
            columns = self._columns("request_records")
        return [self._request_from_row(dict(zip(columns, row))) for row in rows]

    def _request_filters(self, provider_id, status, session_id) -> tuple[str, list]:
        """构建白名单字段过滤条件。"""
        clauses: List[str] = []
        parameters: List[Any] = []
        if provider_id:
            clauses.append("provider_id = ?")
            parameters.append(provider_id)
        if status is not None:
            clauses.append("status = ?")
            parameters.append(status.value)
        if session_id:
            clauses.append("session_id = ?")
            parameters.append(session_id)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", parameters

    def count_requests(self) -> int:
        """返回已持久化逻辑 Request 数量。"""
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM request_records").fetchone()
        return int(row[0]) if row else 0

    def flush(self) -> None:
        """执行 WAL 检查点和完整性检查。"""
        with self._lock:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
                result = self._conn.execute("PRAGMA quick_check").fetchone()
            except sqlite3.Error as exc:
                raise RequestStorageError(f"请求数据库冲刷失败: {exc}") from exc
        if result and result[0] != "ok":
            raise RequestStorageError(f"请求数据库完整性异常: {result[0]}")

    def close(self) -> None:
        """幂等关闭数据库连接。"""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @staticmethod
    def _columns(table: str) -> List[str]:
        columns = {
            "request_records": [
                "request_id", "operation", "provider_id", "model_id", "status",
                "started_at", "session_id", "turn_id", "first_token_at", "completed_at",
                "usage_json", "config_snapshot_json", "error_code", "error_message",
                "tool_call_count", "retry_count", "created_at",
            ],
            "request_attempts": [
                "attempt_id", "request_id", "attempt_number", "status", "started_at",
                "completed_at", "remote_request_id", "error_code", "error_message",
                "usage_json", "created_at",
            ],
        }
        return columns[table]

    @staticmethod
    def _request_values(record: LLMRequestRecord) -> tuple:
        data = record.to_dict()
        return (
            data["request_id"], data["operation"], data["provider_id"], data["model_id"],
            data["status"], data["started_at"], data["session_id"], data["turn_id"],
            data["first_token_at"], data["completed_at"], _json_value(data["usage"]),
            json.dumps(data["config_snapshot"], ensure_ascii=False), data["error_code"],
            data["error_message"], data["tool_call_count"], data["retry_count"],
        )

    @staticmethod
    def _attempt_values(attempt: LLMRequestAttempt) -> tuple:
        data = attempt.to_dict()
        return (
            data["attempt_id"], data["request_id"], data["attempt_number"],
            data["status"], data["started_at"], data["completed_at"],
            data["remote_request_id"], data["error_code"], data["error_message"],
            _json_value(data["usage"]),
        )

    @staticmethod
    def _request_from_row(data: Dict[str, Any]) -> LLMRequestRecord:
        data["usage"] = _parse_json(data.pop("usage_json"))
        data["config_snapshot"] = _parse_json(data.pop("config_snapshot_json")) or {}
        data.pop("created_at", None)
        return LLMRequestRecord.from_dict(data)

    @staticmethod
    def _attempt_from_row(data: Dict[str, Any]) -> LLMRequestAttempt:
        data["usage"] = _parse_json(data.pop("usage_json"))
        data.pop("created_at", None)
        return LLMRequestAttempt.from_dict(data)

    def _rollback(self) -> None:
        try:
            self._conn.execute("ROLLBACK")
        except sqlite3.Error as exc:
            logger.warning("请求数据库事务回滚失败: %s", exc)


def _json_value(value: Any) -> Optional[str]:
    """将可选字典编码为 JSON。"""
    return json.dumps(value, ensure_ascii=False) if value is not None else None


def _parse_json(value: Optional[str]) -> Optional[Dict[str, Any]]:
    """将 JSON 列恢复为字典，损坏值按未知处理。"""
    if not value:
        return None
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


_store_lock = threading.Lock()
_store_instance: Optional[RequestRecordStore] = None


def get_request_record_store() -> RequestRecordStore:
    """返回默认请求记录存储单例。"""
    global _store_instance
    if _store_instance is None:
        with _store_lock:
            if _store_instance is None:
                _store_instance = RequestRecordStore()
    return _store_instance

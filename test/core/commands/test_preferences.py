"""T16、T18、T19 真实后端与受控失败下的快捷键持久化。"""

import sqlite3
from unittest.mock import Mock

import pytest

from core.commands.builtins import FULL_SCREEN, MANAGE_PLUGINS, PROVIDERS, SAVE, SKILLS_PANEL
from core.commands.preferences import Issue, SettingsError, ShortcutStore, STORAGE_KEY, decode, defaults
from core.data import DataNamespace, DataProvider, DataProviderError
from core.display_preferences import APP_CONFIG_PLUGIN_ID, STARTUP_FULLSCREEN
from ui.shortcuts.codec import parse


@pytest.fixture(params=["json", "sqlite"])
def storage(tmp_path, monkeypatch, request):
    """每次在 tmp_path 打开真实 JSON 或 SQLite 数据目录，关闭单例后允许重启核验。"""
    monkeypatch.setenv("INSTRUCTIONX_DATAPROVIDER_BACKEND", request.param)
    monkeypatch.setattr(DataProvider, "_instance", None)
    provider = DataProvider(str(tmp_path))
    store = ShortcutStore(lambda: provider, parse)
    assert store.load().raw == defaults()
    yield provider, store
    if DataProvider._instance is not None:
        DataProvider._instance.close()


def _reopen(provider):
    directory = provider.data_dir
    provider.close()
    DataProvider._instance = None
    instance = DataProvider(str(directory))
    return ShortcutStore(lambda: instance, parse).load()


def _disk(provider):
    return provider.get_plugin_data(APP_CONFIG_PLUGIN_ID, STORAGE_KEY, DataNamespace.PRIVATE, defaults())


def test_whole_document_in_single_private_write(storage, mocker):
    """只写用户覆盖，一次无广播写入两个操作，重启保持顺序和显式解除的区别。"""
    provider, store = storage
    raw = {"version": 1, "overrides": {MANAGE_PLUGINS: [], PROVIDERS: ["Ctrl+K, Ctrl+F", "F8"]}}
    save = mocker.spy(provider, "set_plugin_data")
    notify = mocker.spy(provider, "_notify_subscribers")
    install = Mock()
    doc = store.commit(store.load(), raw, install)
    save.assert_called_once_with(APP_CONFIG_PLUGIN_ID, STORAGE_KEY, raw, DataNamespace.PRIVATE, notify=False)
    install.assert_called_once_with(doc)
    notify.assert_not_called()
    assert _disk(provider) == raw
    restored = _reopen(provider)
    assert restored.values == {MANAGE_PLUGINS: (), PROVIDERS: (parse("Ctrl+K, Ctrl+F"), parse("F8"))}
    assert SAVE not in restored.values


def test_transient_failure_cannot_leak_into_next_write(storage, monkeypatch):
    """T18 强制写盘失败，再保存一个无关启动偏好，缓存、文件和重启都保持旧键。"""
    provider, store = storage
    old = store.commit(store.load(), {"version": 1, "overrides": {PROVIDERS: ["F6"]}}, Mock())
    install = Mock()
    with monkeypatch.context() as patch:
        if provider._use_json_backend:
            patch.setattr("core.data.data_provider.os.replace", Mock(side_effect=OSError("disk full")))
        else:
            patch.setattr(provider._backend, "set_plugin_data", Mock(side_effect=sqlite3.OperationalError()))
        with pytest.raises(SettingsError) as exc:
            store.commit(old, {"version": 1, "overrides": {MANAGE_PLUGINS: ["F6"]}}, install)
        assert exc.value.issue == Issue.WRITE
        install.assert_not_called()
        assert _disk(provider) == old.raw
    provider.set_plugin_data(APP_CONFIG_PLUGIN_ID, STARTUP_FULLSCREEN, True, notify=False)
    assert _disk(provider) == old.raw
    assert _reopen(provider).raw == old.raw


def test_qt_install_error_compensates_on_same_backend(storage):
    """写入成功而窗口安装失败时回写旧配置，不留下已部分转移的绑定。"""
    provider, store = storage
    before = store.commit(store.load(), {"version": 1, "overrides": {MANAGE_PLUGINS: ["F7"]}}, Mock())
    new = {"version": 1, "overrides": {PROVIDERS: ["F7"], MANAGE_PLUGINS: []}}
    with pytest.raises(SettingsError) as exc:
        store.commit(before, new, Mock(side_effect=RuntimeError("qt")))
    assert exc.value.issue == Issue.INSTALL
    assert _reopen(provider).raw == before.raw


def test_compensation_failure_is_explicit(storage, monkeypatch):
    """补偿也失败时明确区分磁盘与运行态，不报告成功。"""
    provider, store = storage
    target = {"version": 1, "overrides": {PROVIDERS: []}}

    def fail_install(_):
        monkeypatch.setattr(provider, "set_plugin_data", Mock(side_effect=DataProviderError("read only")))
        raise RuntimeError("qt")

    with pytest.raises(SettingsError) as exc:
        store.commit(store.load(), target, fail_install)
    assert exc.value.issue == Issue.COMPENSATION
    assert _disk(provider) == target


def test_unknown_version_or_concurrent_write_is_preserved(storage, mocker):
    """未来版本只读，旧草稿也不能覆盖在编辑期间变化的磁盘数据。"""
    provider, store = storage
    old = store.load()
    future = {"version": 13, "overrides": {MANAGE_PLUGINS: ["F6"]}, "unknown": [1]}
    provider.set_plugin_data(APP_CONFIG_PLUGIN_ID, STORAGE_KEY, future, notify=False)
    write = mocker.spy(provider, "set_plugin_data")
    fallback = store.load()
    assert fallback.issue == Issue.VERSION and not fallback.values
    for document, issue in ((old, Issue.CHANGED), (fallback, Issue.VERSION)):
        with pytest.raises(SettingsError) as exc:
            store.commit(document, defaults(), Mock())
        assert exc.value.issue == issue
    write.assert_not_called()
    assert _disk(provider) == future


@pytest.mark.parametrize("value", [None, False, {"version": True}, 1, [], {"version": 1, "overrides": []}])
def test_invalid_root_is_read_only(value):
    """损坏的整个配置不可被意外覆盖。"""
    assert decode(value, parse).issue == Issue.DAMAGED


def test_invalid_overrides_are_isolated_without_losing_unknown_ids():
    """非法过长按键、固定操作的旧覆盖不能破坏有效配置，丢失插件的原始数据保留。"""
    data = {"version": 1, "overrides": {
        SAVE: [], FULL_SCREEN: ["F9"], SKILLS_PANEL: [], "other": "bad", "plugin/missing/run": ["F8"],
        "bad": ["Ctrl+K, Ctrl+F, Ctrl+G"], "bad2": [15], MANAGE_PLUGINS: ["F7", "f7", "F8"],
    }}
    doc = decode(data, parse)
    assert doc.issue is None and doc.raw == data
    assert doc.invalid == {SAVE, FULL_SCREEN, SKILLS_PANEL, "other", "bad", "bad2"}
    assert doc.values[MANAGE_PLUGINS] == (parse("F7"), parse("F8"))
    assert doc.values["plugin/missing/run"] == (parse("F8"),)

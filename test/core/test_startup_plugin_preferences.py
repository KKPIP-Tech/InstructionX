"""默认插件的持久化、坏值回退与独立开关。"""

from unittest.mock import Mock

import pytest

from core.data import DataNamespace, DataProvider
from core.display_preferences import (
    APP_CONFIG_PLUGIN_ID, STARTUP_FULLSCREEN, STARTUP_PLUGIN_ID, STARTUP_SKILLS_VISIBLE,
    StartupLayout, StartupPreferences,
)

_PLUGIN_ID = "4e2e51ab-81ce-4aec-9577-bea8174b2a0a"


@pytest.mark.parametrize("backend", ["sqlite", "json"])
def test_startup_plugin_round_trip_keeps_layout(tmp_path, monkeypatch, backend):
    """两个存储后端独立重开后仍记得选择，清空插件不改变已保存的全屏与面板状态。"""
    monkeypatch.setenv("INSTRUCTIONX_DATAPROVIDER_BACKEND", backend)
    for before, after in (("", _PLUGIN_ID), (_PLUGIN_ID, ""), ("", None)):
        DataProvider._instance = None
        store = DataProvider(data_dir=str(tmp_path))
        try:
            preferences = StartupPreferences(lambda: store)
            if after == _PLUGIN_ID:
                store.register_plugin(APP_CONFIG_PLUGIN_ID, "AppConfig")
                assert preferences.save(STARTUP_FULLSCREEN, True)
                assert preferences.save(STARTUP_SKILLS_VISIBLE, False)
            assert preferences.load() == StartupLayout(True, False, before)
            if after is not None:
                assert preferences.save_plugin_id(after)
                assert store.get_plugin_data(
                    APP_CONFIG_PLUGIN_ID, STARTUP_PLUGIN_ID, DataNamespace.PRIVATE, None,
                ) == after
        finally:
            store.close()
            DataProvider._instance = None


@pytest.mark.parametrize("bad", [None, True, False, 0, 1, {}, [], " ", " id", "id\n", OSError("不可读")])
def test_invalid_or_unreadable_id_never_chooses_a_plugin_or_overwrites_preferences(bad):
    """插件 ID 读取失败或类型错误时不隐式转换、不尝试修复，也不允许通过开关接口改写。"""
    store = Mock()
    values = {STARTUP_FULLSCREEN: True, STARTUP_SKILLS_VISIBLE: False, STARTUP_PLUGIN_ID: bad}

    def read(owner, key, namespace, default):
        assert owner == APP_CONFIG_PLUGIN_ID and namespace == DataNamespace.PRIVATE
        value = values.get(key, default)
        if isinstance(value, Exception):
            raise value
        return value

    store.get_plugin_data.side_effect = read
    preferences = StartupPreferences(lambda: store)
    assert preferences.load() == StartupLayout(True, False)
    with pytest.raises(ValueError):
        preferences.save_plugin_id(bad)
    with pytest.raises(ValueError):
        preferences.save(STARTUP_PLUGIN_ID, True)
    store.set_plugin_data.assert_not_called()

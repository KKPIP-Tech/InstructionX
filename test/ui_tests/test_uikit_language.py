"""框架语言到 UIKit 默认文案与独立插件根的 GUI 回归。"""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QWidget

from core.i18n import I18nSettingsStore, LanguageManager
from InstructionX_UIKit import set_language, set_translations, translate
from InstructionX_UIKit.components import Dialog
from InstructionX_UIKit.i18n import locale_for
from ui.uikit_i18n import install_uikit_language
from ui.work_area.work_area import WorkArea
from utils.logging_tools import LoggerManager


@pytest.fixture
def languages(qapp, tmp_path, monkeypatch, mock_logger):
    """使用隔离 XML 与配置目录，不改变用户偏好。"""
    # 已导入 i18n 的模块仍握有原始类，复用全局日志夹具，避免依赖其他测试先初始化。
    monkeypatch.setattr(LoggerManager, "_instance", mock_logger)
    previous = locale_for(None)
    monkeypatch.setattr(LanguageManager, "_instance", None)
    manager = LanguageManager(settings_store=I18nSettingsStore(tmp_path / "config"))
    text = tmp_path / "example" / "text"
    text.mkdir(parents=True)
    for code in ("zh", "en", "fr", "ru"):
        (text / f"{code}.xml").write_text("<texts/>", encoding="utf-8")
    assert manager.register_plugin_texts("legacy", text.parent)
    manager.set_language("en")
    install_uikit_language()
    install_uikit_language()
    yield manager
    manager.set_language("en")
    set_language(previous)


def test_app_defaults_and_explicit_strings(languages, qtbot):
    """启动即按偏好显示；显式文案和法俄地区保留，缺失的 UIKit 文案回退英语。"""
    automatic, explicit = Dialog(), Dialog(ok_text="确定", cancel_text="取消")
    qtbot.addWidget(automatic)
    qtbot.addWidget(explicit)
    assert automatic.ok_button().text() == "OK"
    for code, cancel in (("zh", "取消"), ("fr", "Cancel"), ("ru", "Cancel"), ("en", "Cancel")):
        assert languages.set_language(code)
        assert automatic.cancel_button().text() == cancel
        assert locale_for(automatic).name().startswith(code)
        assert explicit.cancel_button().text() == "取消"
        assert explicit.ok_button().text() == "确定"
    assert not languages.set_language("invalid")
    assert automatic.ok_button().text() == "OK"


def test_isolated_root_inherits_after_override_removed(languages, qtbot):
    """重复挂载、覆盖、清除、全局切换和销毁后切换不会串扰。"""
    parent = QWidget()
    qtbot.addWidget(parent)
    area = WorkArea(parent)
    plugin = SimpleNamespace(plugin_id="legacy")
    root = QWidget(area.get_widget())
    dialog = Dialog(root)
    sibling = Dialog(area.get_widget())
    area.remember_root(plugin, root)
    area.remember_root(plugin, root)
    assert languages.set_plugin_language("legacy", "zh")
    assert dialog.ok_button().text() == "确定" and sibling.ok_button().text() == "OK"
    set_translations({"dialog.ok": "Local"}, root=root)
    assert languages.set_language("fr")
    assert dialog.cancel_button().text() == "取消"
    assert languages.set_plugin_language("legacy", None)
    assert dialog.cancel_button().text() == "Cancel" and dialog.ok_button().text() == "Local"
    assert sibling.ok_button().text() == "OK"
    root.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert languages.set_plugin_language("legacy", "en")
    assert languages.set_language("zh")
    assert sibling.ok_button().text() == "确定"


def test_explicit_plugin_scope_is_not_replaced(languages, qtbot):
    """插件已自行设定根作用域时，框架不接管其语言。"""
    parent = QWidget()
    qtbot.addWidget(parent)
    area = WorkArea(parent)
    root = QWidget(area.get_widget())
    set_language("zh", root=root)
    area.remember_root(SimpleNamespace(plugin_id="legacy"), root)
    assert languages.set_plugin_language("legacy", "en")
    assert translate("dialog.ok", root=root) == "确定"
    assert translate("dialog.ok") == "OK"


def test_cached_root_follows_latest_owner(languages, qtbot):
    """插件重载转交缓存页后，旧插件覆盖不再改变新页面。"""
    parent = QWidget()
    qtbot.addWidget(parent)
    area = WorkArea(parent)
    root = QWidget(area.get_widget())
    assert languages.set_plugin_language("legacy", "zh")
    area.remember_root(SimpleNamespace(plugin_id="legacy"), root)
    assert translate("dialog.ok", root=root) == "确定"
    area.remember_root(SimpleNamespace(plugin_id="next"), root)
    assert translate("dialog.ok", root=root) == "OK"
    assert languages.set_plugin_language("legacy", None)
    assert languages.set_plugin_language("legacy", "zh")
    assert translate("dialog.ok", root=root) == "OK"

"""Provider 原位编辑、密钥归属、并发控制和错误恢复。"""

from PySide6.QtWidgets import QLineEdit

from core.i18n import tr
from core.llm.catalog import COMPATIBLE_PRESETS, CUSTOM_ADAPTER, PROVIDER_PRESETS
from core.llm.config import LLMConfig, ProviderConflictError
from core.llm.llm_provider import LLMProvider
from core.llm.provider_draft import ProviderDraft
from ui.settings import SettingsPage
from ui.settings.providers import page as page_module
from ui.settings.providers.prompts import Button


def test_preset_form_uses_catalog_without_writing_on_change(opened):
    """枚举所有预设，切换时默认值随模板变化，取消不创建实例和缓存。"""
    page = opened.page
    expected = {**PROVIDER_PRESETS, **COMPATIBLE_PRESETS}
    original = opened.path.read_bytes(), opened.cache.read_bytes()
    page.add.click()
    picker = page.editor.chooser.preset
    assert [picker.itemData(index) for index in range(picker.count())] == list(expected)
    for key, preset in expected.items():
        combo = page.editor.chooser.preset
        combo.setCurrentIndex(combo.findData(key))
        editor = page.editor
        assert editor.fields.name.text() == preset.display_name
        assert editor.fields.address.text() == preset.default_base_url
        assert editor.models.fetch.isHidden() == (not preset.models_endpoint_path)
        assert editor.fields.check.isHidden() == (not preset.models_endpoint_path)
        assert editor.draft.config.adapter == preset.adapter
        assert not editor.draft.dirty
    page.cancel.click()
    assert (opened.path.read_bytes(), opened.cache.read_bytes()) == original
    opened.request.assert_not_called()


def test_create_duplicate_preset_and_custom_endpoint(opened):
    """新增同名预设保留原 ID，免密本地服务按原有自定义适配器保存。"""
    page = opened.page
    page.add.click()
    combo = page.editor.chooser.preset
    combo.setCurrentIndex(combo.findData("deepseek"))
    draft = page.editor.draft
    assert draft.instance_id not in page.cards
    key = draft.instance_id
    page.save.click()
    assert opened.store.get_provider(key).preset_id == "deepseek"
    assert page.cards[key]._state.text() == tr("settings", "providers.pending")
    assert page.cards["deepseek"]._state.text() == tr("settings", "providers.ready")
    page.add.click()
    page.editor.chooser.mode.set_current(1, animate=False)
    editor = page.editor
    editor.fields.name.setText("本地服务")
    editor.fields.address.setText("http://127.0.0.1:9191/v1")
    new_id = editor.draft.instance_id
    page.save.click()
    stored = opened.store.get_provider(new_id)
    assert stored.adapter == CUSTOM_ADAPTER and not stored.preset_id
    assert stored.name == "本地服务" and not stored.api_key
    assert page.cards[new_id]._state.text() == tr("settings", "providers.ready")
    assert list(page.cards)[-2:] == [key, new_id]
    opened.request.assert_not_called()
    assert LLMProvider._instance is None


def test_template_change_requires_decision_and_never_carries_secrets(opened, mocker):
    """存在输入时拒绝切换会恢复选中项，接受后密钥不会跨预设复用。"""
    page = opened.page
    page.add.click()
    old = page.editor
    old.fields.key.setText("temporary")
    combo = old.chooser.preset
    index = combo.findData("kimi-coding")
    ask = mocker.patch.object(page_module, "confirm", side_effect=[False, False, True])
    combo.setCurrentIndex(index)
    assert page.editor is old and combo.currentData() == "openai"
    old.chooser.mode.set_current(1, animate=False)
    assert old.chooser.mode.current() == 0 and old.fields.key.text() == "temporary"
    combo.setCurrentIndex(index)
    assert ask.call_count == 3
    assert page.editor.draft.config.preset_id == "kimi-coding"
    assert page.editor.draft.config.api_key == page.editor.fields.key.text() == ""
    opened.request.assert_not_called()


def test_discard_is_byte_exact_for_both_files(opened):
    """修改名称、原密钥、地址、模型及嵌入开关后取消，两份文件逐字节一致。"""
    before = opened.path.read_bytes(), opened.cache.read_bytes(), opened.store.version
    page = opened.page
    page.cards[opened.key].edit.click()
    editor = page.editor
    assert editor.fields.key.echoMode() == QLineEdit.EchoMode.Password
    assert not any("synthetic-local-secret" in field.text() for field in editor.findChildren(QLineEdit))
    editor.fields.name.setText("待丢弃")
    editor.fields.key.setText("replacement")
    editor.fields.address.setText("https://other.invalid")
    editor.fields.chat.click()
    editor.advanced.click()
    editor.embedding.toggle.click()
    editor.models._rows[0].enabled.click()
    page.cancel.click()
    assert (opened.path.read_bytes(), opened.cache.read_bytes(), opened.store.version) == before
    assert opened.store.get_provider(opened.key).enabled_embedding
    assert opened.store.get_provider(opened.key).api_key == "synthetic-local-secret"
    opened.request.assert_not_called()


def test_preserve_replace_undo_and_explicit_key_removal(opened):
    """留空不清除，删除可撤回，清除和替换均须显式保存。"""
    page, key = opened.page, opened.key
    page.cards[key].edit.click()
    fields = page.editor.fields
    fields.key.setText("synthetic-1")
    fields.key.clear()
    fields.clear_key.click()
    assert page.editor.draft.config.api_key == ""
    assert fields.restore_key.isVisible()
    fields.restore_key.click()
    fields.name.setText("重命名")
    page.save.click()
    assert opened.store.get_provider(key).api_key == "synthetic-local-secret"
    page.cards[key].edit.click()
    page.editor.fields.key.setText("synthetic-2")
    page.save.click()
    assert opened.store.get_provider(key).api_key == "synthetic-2"
    assert b"synthetic-2" not in opened.path.read_bytes()
    page.cards[key].edit.click()
    page.editor.fields.clear_key.click()
    page.save.click()
    saved = opened.store.get_provider(key)
    assert saved.api_key == ""
    assert saved.name == "重命名"
    assert saved.extra["extension"] == {"kept": True}
    assert saved.chat_model == "custom" and saved.embedding_model == "embed"
    opened.request.assert_not_called()


def test_cross_origin_requires_fresh_key_even_after_typing(opened, mocker):
    """旧密钥和本次替换的密钥都不能自动发给改过的服务地址。"""
    page, key = opened.page, opened.key
    page.cards[key].edit.click()
    editor = page.editor
    block = mocker.patch.object(editor.probe, "start")
    for replacement in ("", "typed-before-switch"):
        if replacement:
            editor.fields.key.setText(replacement)
        editor.fields.address.setText(f"https://other{len(replacement)}.invalid/api")
        editor.fields.check.click()
        editor.models.fetch.click()
        page.save.click()
        assert page.editor is editor and editor.status.isVisible()
        assert editor.status.text() == tr("settings", "providers.reenter")
        block.assert_not_called()
        assert opened.store.get_provider(key).api_key == "synthetic-local-secret"
    editor.fields.key.setText("updated-for-new-host")
    page.save.click()
    assert opened.store.get_provider(key).api_key == "updated-for-new-host"
    assert opened.store.load_models_cache(key) is None
    opened.request.assert_not_called()


def test_invalid_form_and_failed_save_keep_editor_and_navigation(opened, mocker):
    """校验或文件错误时不允许换页，保留可重试的全部字段。"""
    page = opened.page
    page.add.click()
    page.editor.chooser.mode.set_current(1, animate=False)
    editor = page.editor
    page.save.click()
    assert editor.status.text() == tr("dialog_llm_settings", "editor.warn.name_required")
    editor.fields.name.setText("待保存")
    editor.fields.address.setText("file:///invalid")
    page.save.click()
    assert editor.status.text() == tr("settings", "providers.bad_url")
    editor.fields.address.setText("https://local.invalid")
    mocker.patch.object(page_module, "leave_choice", return_value=Button.Save)
    warning = mocker.patch.object(page_module, "show_failure")
    mocker.patch.object(LLMConfig, "_write_providers", side_effect=PermissionError("denied"))
    opened.dialog.select_page(SettingsPage.ABOUT)
    assert opened.dialog.stack.currentWidget() is page and page.editor is editor
    assert editor.fields.name.text() == "待保存"
    assert opened.store.get_provider(editor.draft.instance_id) is None
    assert warning.call_args.args[1] == tr("settings", "providers.write_error")


def test_conflict_reloads_on_discard_instead_of_overwriting(opened, mocker):
    """另一路保存先完成，当前页面不覆盖新配置，放弃本地修改后回读。"""
    page = opened.page
    warning = mocker.patch.object(page_module, "show_failure")
    page.cards[opened.key].edit.click()
    page.editor.fields.name.setText("第一份")
    other = ProviderDraft.edit(opened.store, opened.key)
    other.config.name = "第二份"
    other.save()
    page.save.click()
    assert isinstance(warning.call_args.args[-1], ProviderConflictError)
    assert opened.store.get_provider(opened.key).name == "第二份"
    assert page.editor.fields.name.text() == "第一份"
    page.cancel.click()
    assert page.cards[opened.key]._name.accessibleName() == "第二份"


def test_cache_failure_is_a_saved_change_with_separate_warning(opened, mocker):
    """主配置已提交时不误报整笔保存失败，也不允许重复添加。"""
    page = opened.page
    failure = mocker.patch.object(page_module, "show_failure")
    mocker.patch.object(opened.store, "_save_models_cache", side_effect=OSError("cache"))
    page.cards[opened.key].edit.click()
    page.editor.fields.name.setText("已保存")
    page.editor.draft.models.stage_fetched([{"id": "different"}])
    page.save.click()
    assert page.editor is None
    assert opened.store.get_provider(opened.key).name == "已保存"
    failure.assert_called_once_with(page, tr("settings", "providers.cache_error"))


def test_delete_cancels_then_removes_only_the_named_instance(opened, mocker):
    """删除须二次确认，同预设其他实例、本地模型和目录本身都应保留。"""
    page = opened.page
    before = list(page.cards)
    cache = opened.cache.read_bytes()
    ask = mocker.patch.object(page_module, "confirm", side_effect=[False, True])
    for expected in (before, before[1:]):
        page.cards["deepseek"].delete.click()
        assert "DeepSeek API" in ask.call_args.args[1]
        assert list(page.cards) == expected
    assert "deepseek" in COMPATIBLE_PRESETS
    assert opened.cache.read_bytes() == cache
    opened.request.assert_not_called()


def test_corrupt_config_offers_retry_without_overwrite(providers, monkeypatch):
    """损坏配置不被空列表覆盖，修复后可原地重试。"""
    monkeypatch.setattr(LLMConfig, "_instance", None)
    providers.path.write_text("{", encoding="utf8")
    providers.window._action_llm_settings.trigger()
    page = providers.window._settings_dialog.stack.currentWidget()
    assert page.retry.isVisible() and not page.add.isVisible()
    assert providers.path.read_text(encoding="utf8") == "{"
    providers.path.write_text('{"version":2, "providers":{}}', encoding="utf8")
    page.retry.click()
    assert not page.retry.isVisible() and page.add.isVisible()
    assert page.store is not None

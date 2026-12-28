"""模型项编辑、分页、目录显隐、默认项和不同账号的模型来源。"""

from PySide6.QtCore import QTimer

from core.llm.provider_draft import ProviderDraft
from ui.dialog.llm_settings import ModelEditDialog
from ui.settings.providers import models as section_module


def _row(editor, model_id):
    """从真实显示行按稳定 ID 定位，测试不绑定模型顺序。"""
    return next(row for row in editor.models._rows if row.model_id == model_id)


def test_inline_model_edit_preserves_unknown_metadata_and_defaults(opened):
    """改名称和上下文后重读草稿，保留模型扩展键和两类默认选择。"""
    page = opened.page
    page.cards[opened.key].edit.click()
    editor = page.editor
    row = _row(editor, "custom")
    row.expand.click()
    assert row.details.isVisible()
    row.name.setText("新标题")
    row.context.setValue(262144)
    assert editor.default.combo.currentData() == "custom"
    assert editor.embedding.combo.currentData() == "embed"
    assert editor.default.combo.findData("embed") == -1
    assert editor.embedding.combo.findData("custom") == -1
    assert opened.store.get_provider(opened.key).extra["custom_models"][0]["name"] == "测试聊天"
    page.save.click()
    draft = ProviderDraft.edit(opened.store, opened.key)
    saved = next(entry for entry in draft.models.entries() if entry["id"] == "custom")
    assert saved["name"] == "新标题" and saved["context_length"] == 262144
    assert saved["extra_model_key"] == "keep"
    assert draft.config.chat_model == "custom" and draft.config.embedding_model == "embed"


def test_disabling_removing_and_restoring_selected_models(opened, mocker):
    """停用与隐藏清除相应默认项，恢复不会擅自替用户重新选择。"""
    page = opened.page
    page.cards[opened.key].edit.click()
    editor = page.editor
    _row(editor, "custom").enabled.click()
    assert editor.draft.config.chat_model == "" and editor.default.combo.findData("custom") == -1
    assert editor.draft.config.embedding_model == "embed"
    editor.default.combo.setCurrentIndex(editor.default.combo.findData("remote"))
    assert editor.draft.config.chat_model == "remote"
    mocker.patch.object(section_module, "confirm", side_effect=[False, True, True])
    _row(editor, "remote").remove.click()
    assert editor.draft.config.chat_model == "remote"
    _row(editor, "remote").remove.click()
    assert editor.draft.config.chat_model == ""
    assert editor.default.combo.findData("remote") == -1
    editor.models.hidden.click()
    assert [row.model_id for row in editor.models._rows] == ["remote"]
    _row(editor, "remote").remove.click()
    assert editor.models.hidden.isHidden()
    assert editor.default.combo.findData("remote") >= 0
    assert not editor.draft.config.chat_model
    _row(editor, "embed").remove.click()
    assert editor.draft.config.embedding_model == ""
    page.save.click()
    entries = ProviderDraft.edit(opened.store, opened.key).models.entries()
    assert {entry["id"] for entry in entries} == {"remote", "custom"}


def test_new_key_cannot_commit_models_fetched_by_old_key(opened):
    """更换凭据使旧缓存及待保存的列表失效，撤回替换后恢复原来源。"""
    page = opened.page
    page.cards[opened.key].edit.click()
    editor = page.editor
    editor.draft.models.stage_fetched([{"id": "first-account"}])
    editor.models.reload()
    editor.fields.key.setText("other-account")
    assert editor.draft.models.pending is None
    assert {row.model_id for row in editor.models._rows} == {"custom", "embed"}
    editor.fields.key.clear()
    assert editor.draft.models.pending == [{"id": "first-account"}]
    assert _row(editor, "first-account")
    editor.fields.key.setText("new-account")
    page.save.click()
    assert opened.store.load_models_cache(opened.key) is None
    assert opened.store.get_provider(opened.key).api_key == "new-account"
    assert opened.store.get_provider(opened.key).chat_model == "custom"
    opened.request.assert_not_called()


def test_large_model_list_is_bounded_and_can_be_filtered(opened):
    """大量模型只构建当前页，筛选定位末尾模型，翻页不丢修改。"""
    page = opened.page
    page.cards[opened.key].edit.click()
    editor = page.editor
    count = 1000
    editor.draft.models.stage_fetched([{"id": f"catalog-{index:04d}"} for index in range(count)])
    section = editor.models
    section.reload()
    assert len(section._rows) == section_module._PAGE_SIZE
    row = _row(editor, "catalog-0000")
    row.name.setText("编辑过的第一项")
    section.next.click()
    assert section.previous.isEnabled()
    assert "catalog-0000" not in {item.model_id for item in section._rows}
    section.search.setText("0999")
    assert [item.model_id for item in section._rows] == ["catalog-0999"]
    section.search.setText("编辑过")
    assert _row(editor, "catalog-0000").name.text() == "编辑过的第一项"
    section.search.clear()
    assert section._rows[0].model_id == "catalog-0000"
    assert not section.previous.isEnabled()
    page.cancel.click()
    assert opened.store.load_models_cache(opened.key) == [{"id": "remote"}]


def test_manual_add_reuses_validated_form_then_persists_once(opened, monkeypatch):
    """实际打开已有模型表单，新增与进阶参数编辑均只修改未保存副本。"""
    page = opened.page
    version = opened.store.version
    page.cards[opened.key].edit.click()
    editor = page.editor
    accepted = []
    original = ModelEditDialog.exec

    def fill(dialog):
        accepted.append(dialog._id_edit.isReadOnly())
        if not dialog._id_edit.isReadOnly():
            dialog._id_edit.setText("manual")
        dialog._name_edit.setText("新模型")
        dialog._group_edit.setText("测试组")
        dialog._context_spin.setValue(16384)
        dialog._input_price_spin.setValue(1.25)
        dialog.accept()

    def use_form(dialog):
        QTimer.singleShot(0, lambda: fill(dialog))
        return original(dialog)

    monkeypatch.setattr(ModelEditDialog, "exec", use_form)
    editor.models.add.click()
    _row(editor, "manual").more.click()
    assert opened.store.version == version and accepted == [False, True]
    page.save.click()
    draft = ProviderDraft.edit(opened.store, opened.key)
    saved = next(entry for entry in draft.models.entries() if entry["id"] == "manual")
    assert saved["group"] == "测试组" and saved["name"] == "新模型"
    assert saved["context_length"] == 16384 and saved["input_price_per_1m"] == 1.25
    assert opened.store.version == version + 1

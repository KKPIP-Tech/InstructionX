"""Linux 桌面按键的只读解析、查询限制与失败降级。"""

import subprocess

import pytest

from core.commands import linux_keys
from core.commands.linux_keys import PLASMA_FILE, Snapshot, desktops, discover, gnome, plasma


def test_plasma_only_claims_current_keys_and_handles_escaped_commas(tmp_path):
    """当前值包含制表符备选与转义逗号。默认值、注释和非操作条目不可误判为占用。"""
    (tmp_path / PLASMA_FILE).write_text(
        "[kwin]\n_k_friendly_name=F2,F3,F4\n#ignored=F4,none,Test\n"
        "Window=Ctrl+P\\tF8,F6,Window action\n"
        "Another=Ctrl+\\,,none,Title\n"
        "None=none,F7,Not active\nCaption=F9\n",
        encoding="utf-8",
    )
    expected = Snapshot(frozenset(("Ctrl+P", "F8", "Ctrl+,")), True)
    assert plasma(tmp_path) == expected
    assert discover("KDE:PLASMA", tmp_path) == expected


@pytest.mark.parametrize("value", [None, b"\xff", b"a" * (512 * 1024 + 1)], ids=["absent", "invalid", "large"])
def test_unreadable_or_oversized_plasma_config_is_not_an_empty_success(tmp_path, value):
    """不能解析时保留旧占用，不发出一份伪造的空快照。"""
    if value is not None:
        (tmp_path / PLASMA_FILE).write_bytes(value)
    assert not plasma(tmp_path).complete


def test_gnome_reads_only_shortcut_schemas_and_custom_binding_field():
    """只允许查询已知 schema 与合法路径的 binding，不能读取或执行自定义命令。"""
    paths = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"
    calls = []

    def query(args, timeout):
        calls.append(args)
        assert 0 < timeout <= 1.5
        schema = args[1]
        if args[0] == "get":
            assert args == ("get", f"org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:{paths}",
                            "binding")
            return "'<Primary><Shift>comma'"
        assert args[0] == "list-recursively" and len(args) == 2
        if schema.endswith("media-keys"):
            return f"{schema} custom-keybindings ['{paths}', '/bad/', 'x']"
        return (f"{schema} foo ['<Super>f', '<Ctrl>p', 'F8', '<Unknown>z']\n"
                f"{schema} bar @as []\n{schema} bad None\nother x 'F6'")

    assert gnome(query) == Snapshot(frozenset(("Meta+f", "Ctrl+p", "F8", "Ctrl+Shift+,")), True)
    assert len(calls) == 5


def test_missing_schema_preserves_successful_results(monkeypatch, tmp_path):
    """超时、未安装或不支持的桌面环境不阻碍其他已知规则生效。"""
    def query(args, timeout):
        if args[1] == "org.gnome.desktop.wm.keybindings":
            return f"{args[1]} foo ['<Alt>F2']"
        raise subprocess.TimeoutExpired("gsettings", timeout)

    assert gnome(query) == Snapshot(frozenset(("Alt+F2",)), False)
    assert desktops("ubuntu:GNOME") == {"GNOME"}
    monkeypatch.setattr(linux_keys, "gnome", lambda: pytest.fail("不应扫描未知桌面"))
    assert discover("sway", tmp_path) == Snapshot()
    assert discover("XFCE", tmp_path) == Snapshot()

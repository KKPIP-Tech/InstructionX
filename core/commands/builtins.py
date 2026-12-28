"""框架动作的稳定标识。翻译、菜单顺序和 Python 属性改名均不影响设置。"""

MANAGE_PLUGINS = "app.plugins.manage"
GITHUB_KEYS = "app.github.keys"
INSTALL_PLUGIN = "app.plugins.install"
PROVIDERS = "app.settings.providers"
FULL_SCREEN = "window.fullscreen.toggle"
SKILLS_PANEL = "window.skills.toggle"
SETTINGS = "app.settings.open"
SAVE = "workspace.save"

DEFAULTS = {
    MANAGE_PLUGINS: ("Ctrl+P",),
    GITHUB_KEYS: (),
    INSTALL_PLUGIN: (),
    PROVIDERS: ("Ctrl+L",),
    FULL_SCREEN: ("F11",),
    SKILLS_PANEL: ("F12",),
    SETTINGS: (),
}
FIXED = frozenset((FULL_SCREEN, SKILLS_PANEL, SAVE))

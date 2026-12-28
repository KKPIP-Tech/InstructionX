"""
主窗口模块

定义应用程序主窗口类，包含菜单栏、主布局和插件系统集成。
"""

from pathlib import Path
from typing import List, Optional, Tuple

# ===================================================================
# PySide 相关
from PySide6.QtWidgets import (
    QMainWindow, QMenuBar, QWidget,
    QVBoxLayout,
    QDialog,
    QApplication, QGraphicsBlurEffect, QGraphicsScene
)
from PySide6.QtGui import (
    QAction, QCursor, QMouseEvent, QColor, QCloseEvent, QIcon, QSessionManager,
    QImage, QPainter, QPixmap
)
from PySide6.QtCore import Qt, QRectF, QEvent, QTimer

# ===================================================================
# 自定义工具
from ui.skills_panel.panel import (
    SkillsPanel,
    SKILLS_PANEL_COMPACT,
    SKILLS_PANEL_DEFAULT_MODE,
    SKILLS_PANEL_MODES,
    SKILLS_PANEL_RELAXED,
)
from ui.dialog.plugin_management_dialog import PluginManagementDialog
from ui.settings import SettingsDialog, SettingsPage
from ui.dialog.license_dialog import LicenseDialog
from ui.dialog.font_manager_dialog import FontManagerDialog
from ui.dialog.github_plugin_install_dialog import GitHubPluginInstallDialog
from ui.dialog.github_key_manager_dialog import GitHubKeyManagerDialog
from ui.dialog.language_dialog import LanguageDialog
from ui.dialog.llm_settings import LLMSettingsDialog
from ui.work_area.load_error import PluginLoadError
from ui.work_area.work_area import WorkArea
from ui.title_bar import CustomTitleBar
from ui.window_display import WindowDisplayActions
from ui.usage_panel import UsagePanel
from ui.tray import TrayIconManager
from ui.dialog.close_confirm_dialog import CloseChoice, CloseConfirmDialog
from ui.dialog.update_dialog import UpdateDialog
from core.plugin.manager import PluginManager
from core.plugin.plugin_startup import (
    FAILURE_DEPENDENCY_CHECK,
    FAILURE_DEPENDENCY_INSTALL,
    FAILURE_IMPORT,
    FAILURE_INVALID_ENTRY,
    FAILURE_MISSING_MODULE,
    FAILURE_UNEXPECTED,
    PluginLoadFailure,
)
from core.github import get_github_key_manager
from core.data.data_provider import DataProvider, DataNamespace
from core.display_preferences import APP_CONFIG_PLUGIN_ID, StartupPreferences
from core.interfaces import IPlugin, TaskStatus
from core.observability.sanitize import sanitize_text
from core.interfaces.health import HealthSnapshot, sanitize_health_message
from core.plugin.service_health import PluginServiceHealth
from core.task.background_task import BackgroundTaskManager
from core.llm.llm_provider import get_llm_provider
from core.i18n import tr, get_language_manager
from utils.logging_tools import LoggerManager, get_name
from ui.uikit_theme import apply_uikit_theme, requested_theme_mode
from InstructionX_UIKit.theme import ThemeManager
from ui.rhi_surface import prepare_rhi_surface
from ui.native_window_frame import prepare_native_window_frame
from InstructionX_UIKit import T
from InstructionX_UIKit.components import Dialog


# ===================================================================
# 模块级常量
# 窗口最小尺寸与默认尺寸
WINDOW_MIN_WIDTH = 800
WINDOW_MIN_HEIGHT = 600
WINDOW_DEFAULT_WIDTH = 1024
WINDOW_DEFAULT_HEIGHT = 768

# 主容器边距（左、上、右、下）
CONTAINER_MARGIN_LEFT = 8
CONTAINER_MARGIN_TOP = 0
CONTAINER_MARGIN_RIGHT = 8
CONTAINER_MARGIN_BOTTOM = 8

# 窗口阴影参数（预渲染位图 + 9 宫格绘制，不使用 QGraphicsDropShadowEffect）
SHADOW_BLUR_RADIUS = 20
SHADOW_OFFSET_X = 0
SHADOW_OFFSET_Y = 4
SHADOW_COLOR_ALPHA = 80
# 阴影源位图中心圆角矩形的边长（仅供 9 宫格拉伸，与最终窗口尺寸无关）
SHADOW_SOURCE_CONTENT = 64
# 主容器圆角半径（窗口化状态）
WINDOW_CORNER_RADIUS = 8


def _render_shadow_pixmap() -> QPixmap:
    """预渲染窗口阴影源位图（启动后首次绘制时执行一次）。

    阴影形状与主容器一致（圆角矩形），颜色/模糊半径沿用原
    QGraphicsDropShadowEffect 的参数；源位图尺寸固定，绘制时按目标
    矩形做 9 宫格拉伸，因此任意窗口尺寸下都无逐帧渲染开销。
    """
    margin = SHADOW_BLUR_RADIUS
    content = SHADOW_SOURCE_CONTENT
    # 圆角矩形（容器形状）作为阴影实体
    base = QImage(content, content, QImage.Format.Format_ARGB32_Premultiplied)
    base.fill(Qt.GlobalColor.transparent)
    painter = QPainter(base)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, SHADOW_COLOR_ALPHA))
    painter.drawRoundedRect(
        QRectF(0, 0, content, content), WINDOW_CORNER_RADIUS, WINDOW_CORNER_RADIUS)
    painter.end()
    # QGraphicsBlurEffect 与原阴影效果使用同一模糊内核，观感一致
    scene = QGraphicsScene()
    item = scene.addPixmap(QPixmap.fromImage(base))
    item.setPos(margin, margin)
    blur = QGraphicsBlurEffect()
    blur.setBlurRadius(SHADOW_BLUR_RADIUS)
    item.setGraphicsEffect(blur)
    side = content + 2 * margin
    shadow = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    shadow.fill(Qt.GlobalColor.transparent)
    painter = QPainter(shadow)
    scene.render(painter, QRectF(0, 0, side, side), QRectF(0, 0, side, side))
    painter.end()
    return QPixmap.fromImage(shadow)


def _draw_shadow_tiles(painter: QPainter, pixmap: QPixmap,
                       target: "QRectF", tile: int) -> None:
    """把阴影源位图按 9 宫格拉伸绘制到目标矩形（中心区域被容器覆盖，跳过）。

    Args:
        painter: 目标绘制画笔
        pixmap: ``_render_shadow_pixmap`` 预渲染的阴影源位图
        target: 阴影整体目标矩形（窗口坐标，含模糊外扩与偏移）
        tile: 角块边长（源位图中不拉伸的角部尺寸）
    """
    side = pixmap.width()
    xs = (0.0, float(tile), float(side - tile), float(side))
    xt = (float(target.left()), float(target.left() + tile),
          float(target.right() - tile + 1), float(target.right() + 1))
    ys = (0.0, float(tile), float(side - tile), float(side))
    yt = (float(target.top()), float(target.top() + tile),
          float(target.bottom() - tile + 1), float(target.bottom() + 1))
    for row in range(3):
        for col in range(3):
            if row == 1 and col == 1:
                continue
            src = QRectF(xs[col], ys[row],
                         xs[col + 1] - xs[col], ys[row + 1] - ys[row])
            dst = QRectF(xt[col], yt[row],
                         xt[col + 1] - xt[col], yt[row + 1] - yt[row])
            painter.drawPixmap(dst, pixmap, src)

# 应用配置在 DataProvider 中的界面设置键
THEME_SETTING_KEY = "theme"
SKILLS_PANEL_MODE_SETTING_KEY = "skills_panel_mode"
_WINDOW_RESIZE_MARGIN = 8

# 托盘图标路径（基于本文件位置推导，与 main.py 中窗口图标同一推导方式，
# 避免相对 CWD 失效）
TRAY_ICON_FILE = Path(__file__).resolve().parent / "logo.ico"

# 启动失败提示中单条底层错误的最大展示长度，避免对话框被过长堆栈撑开
PLUGIN_FAILURE_DETAIL_MAX_LENGTH = 600

_PLUGIN_FAILURE_REASON_KEYS = {
    FAILURE_DEPENDENCY_CHECK: "reason.dependency_check_failed",
    FAILURE_DEPENDENCY_INSTALL: "reason.dependency_install_failed",
    FAILURE_INVALID_ENTRY: "reason.invalid_plugin_entry",
    FAILURE_MISSING_MODULE: "reason.missing_module",
    FAILURE_IMPORT: "reason.import_failed",
    FAILURE_UNEXPECTED: "reason.unexpected_error",
}


class InstructionXMainWindow(QMainWindow):
    """
    应用程序主窗口

    采用单窗口多面板布局：
    - 顶部：自定义标题栏与菜单栏
    - 中部：支持宽松/紧凑模式的技能面板（插件选择器）
    - 下部：工作区（显示激活的插件界面）

    负责初始化插件系统、响应技能点击、管理工作区内容。
    """

    def __init__(self):
        """先初始化原生窗口与用户偏好，再构造插件界面和托盘。"""
        super().__init__()
        self._logger = LoggerManager()
        self._startup_failure_dialog_shown = False

        # 窗口标志确定后先配置原生边框，再匹配 RHI Surface，避免首个
        # Canvas/RHI 子控件在可见窗口上触发原生句柄重建；Windows 不使用
        # 会把缩放后新增输入区域留给后台窗口的逐像素分层宿主。
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        prepare_native_window_frame(self)
        prepare_rhi_surface(self)

        # 设置初始窗口大小
        self.setMinimumSize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)
        self.resize(WINDOW_DEFAULT_WIDTH, WINDOW_DEFAULT_HEIGHT)

        # 菜单记录用户偏好，系统亮暗变化不应把 auto 改为固定模式。
        self._current_theme = requested_theme_mode()

        # 主题映射：浅色 → 深色 → 跟随系统
        self._theme_map = {'light': 'dark', 'dark': 'auto', 'auto': 'light'}

        # SkillsPanel 尚未创建，先加载模式供菜单和布局使用
        self._load_interface_preferences()
        self._startup_preferences = StartupPreferences(DataProvider)

        self._build_window_content()
        self._setup_window_interaction()
        self._connect_language_signals()

    def _build_window_content(self) -> None:
        """按标题栏、菜单、插件区域的依赖顺序组装内容并监听换肤。"""
        # 创建主容器（用于圆角效果）
        self._container = QWidget()
        self._container.setObjectName("mainContainer")
        self.setCentralWidget(self._container)

        # 主布局
        self._container_layout = QVBoxLayout(self._container)
        self._container_layout.setContentsMargins(
            CONTAINER_MARGIN_LEFT, CONTAINER_MARGIN_TOP,
            CONTAINER_MARGIN_RIGHT, CONTAINER_MARGIN_BOTTOM,
        )
        self._container_layout.setSpacing(0)

        # 创建自定义标题栏
        self._title_bar = CustomTitleBar(self)
        self._container_layout.addWidget(self._title_bar)

        # 创建菜单栏并移到标题栏
        self._display_actions = WindowDisplayActions(self, self._title_bar, self._container_layout)
        self._settings_dialog: Optional[SettingsDialog] = None
        self._create_menus()

        # 创建主布局内容
        self._create_main_layout()

        # 应用容器样式
        self._update_container_style()
        ThemeManager.instance().theme_changed.connect(self._on_theme_changed)

    def _setup_window_interaction(self) -> None:
        """配置边缘拖动、托盘及退出守卫，在接收用户输入前建立状态。"""
        # 容器内阴影：预渲染位图 + 9 宫格绘制（见 paintEvent）。
        # 不用 QGraphicsDropShadowEffect：它会把整个容器子树的绘制重定向到
        # 离屏缓存，而硬件加速视口的帧更新无法触发效果源缓存失效。
        # Windows 外层圆角与阴影由 native_window_frame 经 DWM 提供，
        # 不再通过 WM_NCCALCSIZE 修改客户区，避免 Qt 与 Windows 坐标错位。
        self._shadow_pixmap = None  # 惰性渲染，首次 paintEvent 时生成

        # 边缘 resize 相关变量
        self._resize_margin = _WINDOW_RESIZE_MARGIN
        self._resize_dir = None  # 当前 resize 方向
        self._resize_start = None  # resize 起始位置和窗口大小

        # 开启鼠标追踪，确保 hover 状态下鼠标移动也能触发 mouseMoveEvent，
        # 从而及时更新边缘 resize 光标
        self.setMouseTracking(True)

        # 托盘运行状态（closeEvent 编排用）
        self._force_quit = False            # 显式退出路径置位，closeEvent 直接放行
        self._quit_requested = False        # 退出请求幂等守卫（macOS 防重入 terminate:）
        self._close_dialog_showing = False  # 关闭确认框防重入守卫
        self._active_plugin: Optional[IPlugin] = None  # 当前激活插件，托盘子菜单标记用

        # 创建系统托盘管理器并接线
        self._setup_tray()

    def _connect_language_signals(self) -> None:
        """语言切换时刷新主窗口文案与技能名称，Qt 在窗口销毁时断开连接。"""
        manager = get_language_manager()
        if hasattr(self, "_menu_edit"):
            manager.language_changed.connect(self._retranslate_ui)
        # 技能面板的插件按钮名取自 plugin.plugin_name（插件可本地化该名称），
        # 而按钮文案在创建时固化，故语言变化时需重建按钮（只重建按钮，
        # 不重载插件、不触碰插件实例与工作区内容）；插件级语言覆盖同样会影响
        # 该插件名的语言，故一并接线
        manager.language_changed.connect(self._refresh_skill_names)
        manager.plugin_language_changed.connect(self._refresh_skill_names)

    def show_at_startup(self) -> None:
        """仅供 main 入口首次显示使用。托盘恢复不重新读取启动偏好。"""
        layout = self._startup_preferences.load()
        self._display_actions.skills_visible.setChecked(layout.skills_visible)
        if layout.fullscreen:
            self.showFullScreen()
        else:
            self.show()

    def showEvent(self, event) -> None:
        """主窗口首次显示后提示启动阶段无法加载的插件。"""
        super().showEvent(event)
        if self._startup_failure_dialog_shown:
            return
        self._startup_failure_dialog_shown = True
        self._show_plugin_load_failures()

    def _show_plugin_load_failures(self) -> None:
        """集中展示插件加载失败和核心服务降级，不执行恢复业务逻辑。"""
        manager = getattr(self, "plugin_manager", None)
        get_failures = getattr(manager, "get_plugin_load_failures", None)
        if not callable(get_failures):
            return
        failures = get_failures()
        issues = InstructionXMainWindow._get_service_health_issues(manager)
        if not failures and not issues:
            return
        details = [self._format_plugin_load_failure(failure) for failure in failures]
        details.extend(InstructionXMainWindow._format_health_issues(manager, issues))
        Dialog.info(
            self,
            tr("plugin_startup", "title"),
            tr("plugin_startup", "message", details="\n\n".join(details)),
            ok_text=tr("plugin_startup", "button.acknowledge"),
        )

    @staticmethod
    def _get_service_health_issues(manager):
        """读取健康异常；旧管理器没有该接口时按无异常处理。"""
        get_issues = getattr(manager, "get_service_health_issues", None)
        if not callable(get_issues):
            return {}
        issues = get_issues()
        return issues if isinstance(issues, dict) else {}

    @staticmethod
    def _format_health_issues(manager, issues) -> List[str]:
        """将健康快照格式化为启动提示条目。"""
        formatted = []
        for plugin_id, snapshot in issues.items():
            plugin = manager.get_plugin_by_id(plugin_id)
            name = plugin.plugin_name if plugin is not None else plugin_id
            capabilities = manager.get_unavailable_capabilities(plugin_id)
            formatted.append(
                InstructionXMainWindow._format_service_health_issue(
                    name, snapshot, capabilities
                )
            )
        return formatted

    @staticmethod
    def _format_service_health_issue(name, snapshot: HealthSnapshot, capabilities) -> str:
        """生成脱敏的受影响能力、错误原因、恢复建议和关联 ID。"""
        capability_text = ", ".join(capabilities) if capabilities else "部分核心能力"
        suggestion = PluginServiceHealth.get_recovery_suggestion(snapshot.error_code)
        return tr(
            "plugin_startup", "health.item",
            name=name,
            capabilities=capability_text,
            status=snapshot.status.value,
            detail=sanitize_health_message(snapshot.message),
            suggestion=suggestion,
            correlation_id=snapshot.correlation_id,
        )

    def _format_plugin_load_failure(
        self, failure: PluginLoadFailure
    ) -> str:
        """把单条结构化失败转换为可读文本。"""
        reason_key = _PLUGIN_FAILURE_REASON_KEYS.get(
            failure.reason, "reason.unexpected_error")
        reason_lines = [tr("plugin_startup", reason_key)]
        if failure.missing_dependencies:
            reason_lines.append(tr(
                "plugin_startup",
                "reason.missing_dependencies",
                dependencies=", ".join(failure.missing_dependencies),
            ))
        if failure.missing_module:
            reason_lines.append(tr(
                "plugin_startup",
                "reason.missing_module_name",
                module=failure.missing_module,
            ))
        detail = failure.detail.strip()
        if detail:
            reason_lines.append(tr(
                "plugin_startup",
                "reason.detail",
                detail=detail[:PLUGIN_FAILURE_DETAIL_MAX_LENGTH],
            ))
        return tr(
            "plugin_startup",
            "item",
            name=failure.plugin_name,
            path=str(failure.plugin_dir),
            reason="\n".join(reason_lines),
        )

    def _refresh_skill_names(self, *_args) -> None:
        """语言变化后按新语言重建技能面板按钮（保留激活插件的高亮）

        Args:
            *_args: 信号参数（框架语言代码 / 插件 UUID 与语言），此处不使用
        """
        panel = getattr(self, "skills_panel", None)
        if panel is not None:
            panel.retranslate_ui()

    # ===============================================================
    # GUI 界面
    def menuBar(self) -> QMenuBar:
        """返回标题栏内的主菜单，显式设置了独立菜单时沿用 Qt 的选择。"""
        # 菜单移入自绘标题栏后，QMainWindow 认为其菜单槽为空。再次调用
        # 默认 getter 会创建第二条空菜单，即使隐藏标题栏也会挤占全屏高度。
        title = getattr(self, "_title_bar", None)
        if title is not None and self.menuWidget() is None:
            embedded = title.findChild(QMenuBar, options=Qt.FindChildOption.FindDirectChildrenOnly)
            if embedded is not None:
                return embedded
        return super().menuBar()

    def _create_menus(self) -> None:
        """创建并挂载编辑、AI、帮助菜单。"""
        menu_bar = self.menuBar()
        menu_bar.setNativeMenuBar(False)
        self._title_bar.set_menu_bar(menu_bar)
        self._create_edit_menu(menu_bar)
        self._create_ai_menu(menu_bar)
        self._create_help_menu(menu_bar)
        self._retranslate_ui()

    def _create_edit_menu(self, menu_bar) -> None:
        """创建编辑菜单；模式动作固定在主题与语言之间。"""
        self._menu_edit = menu_bar.addMenu("")
        self._action_plugin_manage = QAction(self)
        self._action_plugin_manage.setShortcut("Ctrl+P")
        self._action_plugin_manage.triggered.connect(self._open_plugin_management_dialog)
        self._menu_edit.addAction(self._action_plugin_manage)
        self._action_font_manage = QAction(self)
        self._action_font_manage.triggered.connect(self._open_font_manager_dialog)
        self._menu_edit.addAction(self._action_font_manage)
        self._menu_theme_action = QAction(self)
        self._menu_theme_action.triggered.connect(self._cycle_theme)
        self._menu_edit.addAction(self._menu_theme_action)
        self._action_skills_mode = QAction(self)
        self._action_skills_mode.triggered.connect(self._toggle_skills_panel_mode)
        self._menu_edit.addAction(self._action_skills_mode)
        self._action_language = QAction(self)
        self._action_language.triggered.connect(self._open_language_dialog)
        self._menu_edit.addAction(self._action_language)
        self._add_github_actions()
        self._display_actions.add_to_menu(self._menu_edit)
        self._menu_edit.addSeparator()
        self._action_settings = QAction(self)
        self._action_settings.triggered.connect(self._open_settings)
        self._menu_edit.addAction(self._action_settings)

    def _add_github_actions(self) -> None:
        """添加编辑菜单中的 GitHub Key 与安装动作。"""
        self._action_github_keys = QAction(self)
        self._action_github_keys.triggered.connect(self._open_github_key_manager)
        self._menu_edit.addAction(self._action_github_keys)
        self._menu_edit.addSeparator()
        self._action_github_install = QAction(self)
        self._action_github_install.triggered.connect(self._open_github_plugin_install_dialog)
        self._menu_edit.addAction(self._action_github_install)

    def _create_help_menu(self, menu_bar) -> None:
        """创建帮助菜单及其全部动作。"""
        self._menu_help = menu_bar.addMenu("")
        self._action_check_update = QAction(self)
        self._action_check_update.triggered.connect(self._open_update_dialog)
        self._menu_help.addAction(self._action_check_update)
        self._action_about = QAction(self)
        self._action_about.triggered.connect(self._open_about_dialog)
        self._menu_help.addAction(self._action_about)
        self._action_license = QAction(self)
        self._action_license.triggered.connect(self._open_license_dialog)
        self._menu_help.addAction(self._action_license)

    def _retranslate_ui(self) -> None:
        """集中重设主窗口全部用户可见文案（初始化末尾与语言切换时调用）"""
        self._menu_edit.setTitle(tr("main_window", "menu.edit"))
        self._action_settings.setText(tr("settings", "menu"))
        self._action_plugin_manage.setText(
            tr("main_window", "menu.edit.plugin_management"))
        self._action_font_manage.setText(
            tr("main_window", "menu.edit.font_management"))
        self._menu_theme_action.setToolTip(
            tr("main_window", "menu.edit.toggle_theme.tooltip"))
        self._action_language.setText(tr("main_window", "menu.edit.language"))
        self._action_github_keys.setText(
            tr("main_window", "menu.edit.github_keys"))
        self._action_github_install.setText(
            tr("main_window", "menu.edit.install_from_github"))
        self._action_github_install.setStatusTip(
            tr("main_window", "menu.edit.install_from_github.status_tip"))
        self._ai_menu.setTitle(tr("main_window", "menu.ai"))
        self._action_llm_settings.setText(tr("main_window", "menu.ai.llm_settings"))
        self._action_usage.setText(tr("main_window", "menu.ai.usage"))
        self._menu_help.setTitle(tr("main_window", "menu.help"))
        self._action_check_update.setText(tr("main_window", "menu.help.check_updates"))
        self._action_about.setText(tr("main_window", "menu.help.about"))
        self._action_license.setText(tr("main_window", "menu.help.licenses"))
        self._update_theme_action_text()
        self._update_skills_mode_action()
        self._display_actions.retranslate_ui()


    def _create_main_layout(self) -> None:
        """
        创建主布局

        初始化插件管理器，加载插件，创建技能面板和工作区。
        """

        # 创建内容布局（用于技能面板和工作区）
        content_layout = QVBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(5)
        self._container_layout.addLayout(content_layout)

        # 初始化插件管理器
        self.plugin_manager = PluginManager()
        self.plugin_manager.load_plugins()

        # 应用自定义插件顺序
        self.plugin_manager.apply_custom_order()

        # 创建并添加 SkillsPanel（固定高度）
        self.skills_panel = SkillsPanel(self._container)
        self.skills_panel.set_display_mode(self._skills_panel_mode)
        self.skills_panel.set_plugin_manager(self.plugin_manager)
        self.skills_panel.load_skills_from_manager()
        content_layout.addWidget(self.skills_panel)
        self._display_actions.skills_visible.toggled.connect(self.skills_panel.setVisible)

        # 创建工作区（可伸缩）
        self.work_area = WorkArea(self._container)
        content_layout.addWidget(self.work_area.get_widget(), stretch=1)
        self._display_actions.skills_visible.toggled.connect(self.work_area.set_skills_visible)
        self.work_area.show_skills_requested.connect(self._display_actions.skills_visible.trigger)

        # 设置清除高亮的回调
        self.work_area.set_clear_highlight_callback(self.skills_panel.clear_active_state)

        # 连接技能点击信号
        self.skills_panel.skill_clicked.connect(self._on_skill_clicked)

    def _on_skill_clicked(self, plugin: IPlugin) -> None:
        """仅最后一次点击可以挂载页面，失败时允许用户从工作区重试。"""
        if self._quit_requested:
            return
        self._active_plugin = None
        area = self.work_area
        request = area.plan_mount()
        area.clear_keep_highlight()
        if not area.is_current(request) or self._quit_requested:
            return
        try:
            root = plugin.get_widget(parent=area.get_widget())
            if not area.is_current(request) or self._quit_requested:
                area.discard_stale(plugin, root)
                return
            if root is None:
                raise ValueError("插件未返回界面控件")
            area.remember_root(plugin, root)
            if not area.is_current(request) or self._quit_requested:
                return
            area.add_widget(root)
            if area.is_current(request):
                self._active_plugin = plugin
        except Exception as exc:
            plugin_id = getattr(plugin, "plugin_id", None) or type(plugin).__name__
            self._logger.error(get_name(), f"插件 {plugin_id} 界面加载失败: {sanitize_text(exc)}")
            area.discard_failed(request)
            if not area.is_current(request) or self._quit_requested:
                return
            error = PluginLoadError(str(plugin.plugin_name), lambda: self._on_skill_clicked(plugin))
            area.add_widget(error)

    def _open_plugin_management_dialog(self):
        """打开插件管理对话框（安装/升级/降级/卸载/分组/排序）"""
        dialog = PluginManagementDialog(self.plugin_manager, self)
        dialog.plugins_changed.connect(self._on_plugins_changed)
        dialog.exec()

    def _open_settings(self) -> None:
        """编辑菜单从界面设置页进入。"""
        self._show_settings(SettingsPage.APPEARANCE)

    def _show_settings(self, category: SettingsPage) -> None:
        """在同一个设置窗口显示指定分类，保持工作区及当前插件不变。"""
        if self._settings_dialog is None:
            dialog = SettingsDialog(self, self._skills_panel_mode, self._startup_preferences)
            dialog.theme_selected.connect(self._set_theme)
            dialog.density_selected.connect(self._set_skills_panel_mode)
            dialog.fonts_requested.connect(self._open_font_manager_dialog)
            dialog.update_requested.connect(self._open_update_dialog)
            dialog.components_requested.connect(self._open_license_dialog)
            dialog.finished.connect(self._release_settings)
            self._settings_dialog = dialog
        self._settings_dialog.select_page(category)
        if not self._settings_dialog.isVisible():
            self._settings_dialog.open()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _release_settings(self) -> None:
        """退出设置后释放各页面及其信号连接。"""
        dialog, self._settings_dialog = self._settings_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _open_font_manager_dialog(self):
        """打开字体管理对话框（安装/卸载/预览）"""
        dialog = FontManagerDialog(self._settings_dialog or self)
        dialog.exec()
        dialog.deleteLater()

    def _open_language_dialog(self):
        """打开界面语言选择对话框（确定后实时切换语言）"""
        dialog = LanguageDialog(self)
        dialog.exec()

    def _open_github_key_manager(self):
        """打开 GitHub Key 管理器。"""
        dialog = GitHubKeyManagerDialog(
            get_github_key_manager(),
            self.plugin_manager.registry,
            self,
        )
        dialog.exec()

    def _on_plugins_changed(self):
        """插件集合或分组排序变化后的统一刷新"""
        self._active_plugin = None
        self.work_area.clear(retain=self.plugin_manager.get_all_plugins())
        self.skills_panel.load_skills_from_manager()

    def _open_update_dialog(self):
        """仅在帮助菜单或关于页手动请求后创建检查任务。"""
        dialog = UpdateDialog(self._settings_dialog or self)
        dialog.update_started.connect(self._on_update_started)
        dialog.exec()
        dialog.deleteLater()

    def _on_update_started(self, tag_name: str):
        """外部向导启动后延迟静默退出，让更新弹窗先完成关闭。"""
        self._force_quit = True
        QTimer.singleShot(0, self._quit_application)

    def _open_about_dialog(self):
        """帮助菜单直达关于页。"""
        self._show_settings(SettingsPage.ABOUT)

    def _open_license_dialog(self):
        """打开组件许可对话框"""
        dialog = LicenseDialog(self._settings_dialog or self)
        dialog.exec()
        dialog.deleteLater()

    def _open_github_plugin_install_dialog(self):
        """打开从 GitHub 安装插件对话框"""
        dialog = GitHubPluginInstallDialog(self)
        dialog.plugin_installed.connect(self._on_github_plugin_installed)
        dialog.exec()

    def _on_github_plugin_installed(self, results):
        """GitHub 插件安装完成后的回调：重新加载插件并刷新技能面板"""
        # 重新扫描插件目录加载新插件（此前只刷新面板导致新插件不可见）
        self.plugin_manager.reload_plugins()
        self._on_plugins_changed()
        # 注意：安装结果提示由 GitHubPluginInstallDialog 统一弹出，
        # 此处不再重复弹窗（避免安装成功时出现双弹窗）。

    def _load_interface_preferences(self) -> None:
        """加载主题与 Skills Area 模式，各配置失败独立回退。"""
        self._skills_panel_mode = SKILLS_PANEL_DEFAULT_MODE
        self._load_saved_theme()
        self._load_saved_skills_panel_mode()

    def _load_saved_theme(self):
        """从 DataProvider 加载保存的主题设置"""
        try:
            provider = DataProvider()
            # 注册应用配置插件（如果不存在）
            try:
                provider.register_plugin(APP_CONFIG_PLUGIN_ID, "AppConfig")
            except Exception as e:
                # 已注册过属正常情况，忽略
                self._logger.debug(get_name(), f"注册应用配置插件跳过（可能已注册）: {e}")

            # 读取保存的主题
            saved_theme = provider.get_plugin_data(
                APP_CONFIG_PLUGIN_ID, THEME_SETTING_KEY,
                DataNamespace.PRIVATE, "auto"
            )

            if saved_theme != self._current_theme:
                apply_uikit_theme(QApplication.instance(), saved_theme)
                self._current_theme = requested_theme_mode()
        except Exception as e:
            # 加载失败时使用默认主题，但不静默吞掉错误
            self._logger.warning(get_name(), f"加载保存的主题设置失败，使用默认主题: {e}")

    def _save_theme(self, theme: str):
        """保存主题设置到 DataProvider"""
        try:
            provider = DataProvider()
            # 确保应用配置插件已注册
            try:
                provider.register_plugin(APP_CONFIG_PLUGIN_ID, "AppConfig")
            except Exception as e:
                # 已注册过属正常情况，忽略
                self._logger.debug(get_name(), f"注册应用配置插件跳过（可能已注册）: {e}")

            provider.set_plugin_data(
                APP_CONFIG_PLUGIN_ID, THEME_SETTING_KEY,
                theme, DataNamespace.PRIVATE, notify=False
            )
        except Exception as e:
            # 保存失败不阻断主题切换，但记录日志便于排查
            self._logger.warning(get_name(), f"保存主题设置失败: {e}")
            self._report_unsaved_appearance()

    def _load_saved_skills_panel_mode(self) -> None:
        """读取 Skills Area 模式；读取失败或值非法时回退默认紧凑模式。"""
        try:
            saved_mode = DataProvider().get_plugin_data(
                APP_CONFIG_PLUGIN_ID,
                SKILLS_PANEL_MODE_SETTING_KEY,
                DataNamespace.PRIVATE,
                SKILLS_PANEL_DEFAULT_MODE,
            )
        except Exception as exc:
            self._logger.warning(
                get_name(), f"加载技能区模式失败，使用默认紧凑模式: {exc}"
            )
            saved_mode = SKILLS_PANEL_DEFAULT_MODE
        if saved_mode not in SKILLS_PANEL_MODES:
            self._logger.warning(
                get_name(), f"技能区模式配置非法: {saved_mode}，使用默认紧凑模式"
            )
            saved_mode = SKILLS_PANEL_DEFAULT_MODE
        self._skills_panel_mode = saved_mode

    def _save_skills_panel_mode(self) -> None:
        """保存当前 Skills Area 模式，失败不阻断本次界面切换。"""
        try:
            DataProvider().set_plugin_data(
                APP_CONFIG_PLUGIN_ID,
                SKILLS_PANEL_MODE_SETTING_KEY,
                self._skills_panel_mode,
                DataNamespace.PRIVATE,
                notify=False,
            )
        except Exception as exc:
            self._logger.warning(get_name(), f"保存技能区模式失败: {exc}")
            self._report_unsaved_appearance()

    def _report_unsaved_appearance(self) -> None:
        """保留当前外观，并向设置页说明偏好未保存。"""
        if self._settings_dialog is not None:
            Dialog.info(self._settings_dialog, tr("common", "warning"), tr("settings", "unsaved"))

    def _toggle_skills_panel_mode(self, checked: bool) -> None:
        """根据菜单触发在当前模式之间切换，不使用勾选状态。"""
        mode = (
            SKILLS_PANEL_RELAXED
            if self._skills_panel_mode == SKILLS_PANEL_COMPACT
            else SKILLS_PANEL_COMPACT
        )
        self._set_skills_panel_mode(mode)

    def _set_skills_panel_mode(self, mode: str) -> None:
        """应用并保存 Skills Area 模式。"""
        if mode not in SKILLS_PANEL_MODES:
            raise ValueError(f"未知技能面板模式: {mode}")
        self._skills_panel_mode = mode
        panel = getattr(self, "skills_panel", None)
        if panel is not None:
            panel.set_display_mode(mode)
        self._update_skills_mode_action()
        self._save_skills_panel_mode()

    def _update_skills_mode_action(self) -> None:
        """同步编辑菜单动作的模式文案和提示。"""
        action = getattr(self, "_action_skills_mode", None)
        if action is None:
            return
        mode_label = tr("skills_panel", f"mode.{self._skills_panel_mode}")
        action.setText(
            tr("main_window", "menu.edit.skills_mode.current", mode=mode_label)
        )
        tooltip = tr("main_window", "menu.edit.skills_mode.tooltip")
        action.setToolTip(tooltip)
        action.setStatusTip(tooltip)

    def _update_theme_action_text(self):
        """更新主题菜单项文字，显示当前主题"""
        if not hasattr(self, "_menu_theme_action"):
            return
        theme_label_keys = {
            'light': 'theme.light', 'dark': 'theme.dark', 'auto': 'theme.auto',
        }
        label = tr("main_window",
                   theme_label_keys.get(self._current_theme, 'theme.auto'))
        self._menu_theme_action.setText(
            tr("main_window", "menu.edit.toggle_theme.current", label=label))

    def _on_theme_changed(self, _effective: str) -> None:
        """跟随系统和插件发起的换肤，不把临时模式写入用户配置。"""
        self._current_theme = requested_theme_mode()
        self._update_container_style()
        self._update_theme_action_text()

    def _cycle_theme(self):
        """循环切换主题：浅色 → 深色 → 跟随系统"""
        self._set_theme(self._theme_map.get(self._current_theme, 'auto'))

    def _set_theme(self, mode: str) -> None:
        """从菜单或设置界面应用并保存主题偏好（含跟随系统）。"""
        self._current_theme = mode
        apply_uikit_theme(QApplication.instance(), mode)
        self._save_theme(mode)

    def _open_llm_settings_dialog(self):
        """
        打开 LLM 设置对话框

        新版对话框为自动保存语义（编辑即时落盘）；LLMProvider 具备惰性
        刷新，此处 Accepted 后的 reload_config() 为幂等保底调用。
        """
        dialog = LLMSettingsDialog(self)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            # 幂等保底：确保 LLM Provider 配置为最新
            get_llm_provider().reload_config()
        # 对话框以主窗口为父对象，exec 返回后不会自动销毁；
        # 显式 deleteLater 释放其 C++ 对象树（含配置订阅面板），
        # 避免多次打开累积隐藏对话框与悬挂回调
        dialog.deleteLater()

    def _open_usage_panel(self):
        """打开用量查询面板对话框"""
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("main_window", "dialog.usage.title"))
        dialog.setMinimumSize(900, 600)
        # 尺寸对齐用量面板 Demo 的设计密度（1100×760）
        dialog.resize(1100, 760)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(0, 0, 0, 0)
        usage_panel = UsagePanel(dialog)
        layout.addWidget(usage_panel)
        dialog.exec()
        dialog.deleteLater()

    # ===============================================================
    # AI 菜单
    # ===============================================================

    def _create_ai_menu(self, menu_bar):
        """创建 AI 菜单（文案统一由 _retranslate_ui 设置）"""
        self._ai_menu = menu_bar.addMenu("")

        # LLM 设置
        self._action_llm_settings = QAction(self)
        self._action_llm_settings.setShortcut("Ctrl+L")
        self._action_llm_settings.triggered.connect(self._open_llm_settings_dialog)
        self._ai_menu.addAction(self._action_llm_settings)

        # 用量查询
        self._action_usage = QAction(self)
        self._action_usage.triggered.connect(self._open_usage_panel)
        self._ai_menu.addAction(self._action_usage)

    def _update_container_style(self):
        """更新容器样式（圆角/最大化状态），适配当前主题"""
        window_bg = T("color.bg.base")
        border_color = T("color.border")

        if self.isMaximized() or self.isFullScreen():
            # 最大化/全屏时移除圆角（阴影由 paintEvent 按窗口状态跳过）
            self._container.setStyleSheet(f"""
                QWidget#mainContainer {{
                    background-color: {window_bg};
                    border-radius: 0px;
                }}
            """)
        else:
            # 还原时显示圆角
            self._container.setStyleSheet(f"""
                QWidget#mainContainer {{
                    background-color: {window_bg};
                    border-radius: {WINDOW_CORNER_RADIUS}px;
                    border: 1px solid {border_color};
                }}
            """)

    def nativeEvent(self, eventType, message):
        """
        保留原生事件接口，当前不拦截任何消息。
        先前拦截 WM_NCCALCSIZE 会导致 Qt 与 Windows 坐标系错位，
        阴影改用预渲染位图 9 宫格绘制（见 paintEvent）。
        """
        return super().nativeEvent(eventType, message)

    def paintEvent(self, event) -> None:  # noqa: N802
        """窗口化状态下先绘制窗口阴影，再交给基类绘制。

        阴影为预渲染位图的 9 宫格拉伸，常数时间完成，不参与子控件的
        逐帧重绘；最大化/全屏时跳过（与原阴影效果的启停行为一致）。
        """
        if not self.isMaximized() and not self.isFullScreen():
            self._paint_window_shadow()
        super().paintEvent(event)

    def _paint_window_shadow(self) -> None:
        """在容器外圈绘制 9 宫格拉伸的预渲染阴影（超出窗口部分自然裁剪）。"""
        if self._shadow_pixmap is None:
            self._shadow_pixmap = _render_shadow_pixmap()
        tile = SHADOW_BLUR_RADIUS + SHADOW_SOURCE_CONTENT // 2
        target = QRectF(self._container.geometry().adjusted(
            -SHADOW_BLUR_RADIUS, -SHADOW_BLUR_RADIUS,
            SHADOW_BLUR_RADIUS, SHADOW_BLUR_RADIUS,
        ).translated(SHADOW_OFFSET_X, SHADOW_OFFSET_Y))
        # 布局未完成时目标矩形可能小于角块，跳过避免反向拉伸
        if target.width() < 2 * tile or target.height() < 2 * tile:
            return
        painter = QPainter(self)
        _draw_shadow_tiles(painter, self._shadow_pixmap, target, tile)
        painter.end()

    def changeEvent(self, event: QEvent) -> None:
        """按实际窗口状态同步显示开关、标题栏和容器装饰。"""
        if event.type() == event.Type.WindowStateChange:
            self._display_actions.sync_window_state(event.oldState())
            fixed = self.isMaximized() or self.isFullScreen()
            self._title_bar.set_maximized(fixed)
            if fixed:
                # 进入全屏时鼠标可能仍停在缩放边缘，不能沿用原来的拖动起点。
                self._resize_dir = None
                self._resize_start = None
                self.unsetCursor()
            # 容器圆角样式统一由 _update_container_style 处理，避免重复代码；
            # 阴影由 paintEvent 按窗口状态自动启停
            self._update_container_style()
        super().changeEvent(event)

    # ===============================================================
    # 边缘 resize 功能
    def _get_resize_direction(self, pos: QMouseEvent) -> Optional[str]:
        """按鼠标事件 pos 返回边或角的方向。全屏、最大化或未命中时返回 None。"""
        if self.isMaximized() or self.isFullScreen():
            return None

        margin = self._resize_margin
        x, y = pos.pos().x(), pos.pos().y()
        width = self.width()
        height = self.height()

        # 检测是否在边缘区域
        on_left = x < margin
        on_right = x > width - margin
        on_top = y < margin
        on_bottom = y > height - margin

        if on_top and on_left:
            return 'top-left'
        elif on_top and on_right:
            return 'top-right'
        elif on_bottom and on_left:
            return 'bottom-left'
        elif on_bottom and on_right:
            return 'bottom-right'
        elif on_top:
            return 'top'
        elif on_bottom:
            return 'bottom'
        elif on_left:
            return 'left'
        elif on_right:
            return 'right'
        return None

    def _get_resize_cursor(self, direction: Optional[str]) -> Qt.CursorShape:
        """根据 resize 方向获取对应的光标样式"""
        cursor_map = {
            'top': Qt.CursorShape.SizeVerCursor,
            'bottom': Qt.CursorShape.SizeVerCursor,
            'left': Qt.CursorShape.SizeHorCursor,
            'right': Qt.CursorShape.SizeHorCursor,
            'top-left': Qt.CursorShape.SizeFDiagCursor,
            'top-right': Qt.CursorShape.SizeBDiagCursor,
            'bottom-left': Qt.CursorShape.SizeBDiagCursor,
            'bottom-right': Qt.CursorShape.SizeFDiagCursor,
        }
        return cursor_map.get(direction, Qt.CursorShape.ArrowCursor)

    def mouseMoveEvent(self, event: QMouseEvent):
        """处理鼠标移动事件 - 边缘检测和 resize"""
        # 如果正在执行 resize 操作
        if self._resize_dir and event.buttons() == Qt.MouseButton.LeftButton:
            self._do_resize(event)
            return

        # 否则检测边缘位置
        direction = self._get_resize_direction(event)
        if direction:
            cursor = self._get_resize_cursor(direction)
            self.setCursor(QCursor(cursor))
            self._resize_dir = direction
        else:
            if self._resize_dir:
                self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
                self._resize_dir = None

        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        """处理鼠标按下事件 - 开始 resize"""
        if event.button() == Qt.MouseButton.LeftButton:
            direction = self._get_resize_direction(event)
            if direction:
                self._resize_dir = direction
                self._resize_start = {
                    'pos': event.globalPosition().toPoint(),
                    'geometry': self.geometry()
                }
                return

        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        """处理鼠标释放事件 - 结束 resize"""
        if event.button() == Qt.MouseButton.LeftButton:
            self._resize_dir = None
            self._resize_start = None
            # 恢复默认光标
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))

        super().mouseReleaseEvent(event)

    def _do_resize(self, event: QMouseEvent) -> None:
        """按鼠标位移调整普通窗口，忽略切换窗口状态后迟到的拖动事件。"""
        if not self._resize_start or not self._resize_dir:
            return
        if self.isFullScreen() or self.isMaximized():
            return

        start_geo = self._resize_start['geometry']
        delta = event.globalPosition().toPoint() - self._resize_start['pos']
        direction = self._resize_dir
        new_x, new_y, new_width, new_height = start_geo.getRect()

        # 根据方向调整窗口几何
        if 'left' in direction:
            new_x = start_geo.x() + delta.x()
            new_width = start_geo.width() - delta.x()
        if 'right' in direction:
            new_width = start_geo.width() + delta.x()
        if 'top' in direction:
            new_y = start_geo.y() + delta.y()
            new_height = start_geo.height() - delta.y()
        if 'bottom' in direction:
            new_height = start_geo.height() + delta.y()

        # 应用最小尺寸限制；从左/上边缘缩放被钳制时同步回推 x/y，
        # 否则窗口右/下边缘会随鼠标继续移动，造成窗口整体漂移
        min_w = self.minimumWidth()
        min_h = self.minimumHeight()
        if new_width < min_w:
            if 'left' in direction:
                new_x = start_geo.x() + start_geo.width() - min_w
            new_width = min_w
        if new_height < min_h:
            if 'top' in direction:
                new_y = start_geo.y() + start_geo.height() - min_h
            new_height = min_h

        # 调整窗口位置和大小
        self.setGeometry(new_x, new_y, new_width, new_height)

    # ===============================================================
    # 系统托盘与关闭编排
    # ===============================================================

    def closeEvent(self, event: QCloseEvent) -> None:
        """拦截关闭事件（叉子 / Alt+F4 / 任务栏右键关闭的统一拦截点）。

        每次弹窗询问「退出程序 / 最小化到托盘 / 取消」（不提供记忆选项，
        每次必问）；显式退出路径（托盘菜单「退出」）直接放行。
        """
        if self._force_quit:
            # 托盘菜单「退出」等显式退出路径：放行关闭并显式结束事件循环
            # （setQuitOnLastWindowClosed(False) 后关窗不再自动退出）
            event.accept()
            self._request_application_quit()
            return
        if self._close_dialog_showing:
            # 防重入：确认框弹出期间的重复关闭触发（Alt+F4 连按等）直接忽略
            event.ignore()
            return
        choice = self._ask_close_choice()
        self._dispatch_close_choice(choice, event)

    def _ask_close_choice(self) -> CloseChoice:
        """弹出关闭确认对话框（模态，每次必问），期间置防重入守卫。

        Returns:
            用户选择的三值枚举；Esc / 对话框叉号等价于 CANCEL
        """
        self._close_dialog_showing = True
        try:
            return CloseConfirmDialog.ask(self)
        finally:
            self._close_dialog_showing = False

    def _dispatch_close_choice(self, choice: CloseChoice, event: QCloseEvent) -> None:
        """按用户在确认框中的选择分发关闭行为。

        Args:
            choice: 用户在确认框中的选择
            event: 原始关闭事件（按分支 accept / ignore）
        """
        if choice is CloseChoice.EXIT:
            # setQuitOnLastWindowClosed(False) 后关窗不再自动退出，需显式 quit
            self._force_quit = True
            event.accept()
            self._request_application_quit()
            return
        if choice is CloseChoice.MINIMIZE_TO_TRAY:
            event.ignore()
            self._minimize_to_tray()
            return
        # 取消：忽略关闭事件，窗口保持原状
        event.ignore()

    def _setup_tray(self) -> None:
        """创建托盘管理器并接线（信号连接、状态子菜单数据回调注入）。"""
        self._tray_manager = TrayIconManager(QIcon(str(TRAY_ICON_FILE)), parent=self)
        self._tray_manager.set_status_providers(
            self._collect_running_plugins, self._collect_running_tasks
        )
        self._tray_manager.show_main_window_requested.connect(self._restore_from_tray)
        self._tray_manager.quit_requested.connect(self._quit_application)
        self._tray_manager.plugin_activate_requested.connect(
            self._activate_plugin_from_tray
        )
        # 退出事件循环前隐藏托盘图标，避免通知区域残留幽灵图标；
        # 在主窗口内接线（而非 main.py），main.py 无需感知托盘存在
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._tray_manager.hide)
            self._setup_session_quit_guard(app)

    def _setup_session_quit_guard(self, app: QApplication) -> None:
        """接线 Windows 注销/关机守卫：会话结束时静默退出，不弹确认框。

        Windows 注销/关机要求各进程快速响应结束会话；若此时弹出模态
        确认框无人点击，系统关机会被本程序阻塞（「该应用阻止关机」）。
        commitDataRequest 是 QGuiApplication 提供的会话结束信号
        （Windows 上对应 WM_QUERYENDSESSION），回调中直接置 _force_quit
        并退出事件循环：随后系统下发的 closeEvent 因 _force_quit 已置位
        而直接 accept，不再弹窗、不阻塞关机。
        """
        # hasattr 兜底防御极端裁剪环境；Qt6 桌面平台该信号为标准能力
        if hasattr(app, "commitDataRequest"):
            app.commitDataRequest.connect(self._on_commit_data_request)

    def _on_commit_data_request(self, _manager: QSessionManager) -> None:
        """会话结束（注销/关机）回调：置显式退出标记并静默退出事件循环。

        Args:
            _manager: 会话管理器（Qt 传入，本应用无需与之交互）
        """
        self._force_quit = True
        self._request_application_quit()

    def _minimize_to_tray(self) -> None:
        """最小化到系统托盘：隐藏主窗口、托盘图标驻留并弹通知提示。

        托盘不可用（如裸 GNOME 桌面）时降级为普通最小化并记 WARNING。
        """
        if not self._tray_manager.is_tray_available():
            self._logger.warning(
                get_name(), "系统托盘不可用，「最小化到托盘」降级为普通最小化"
            )
            self.showMinimized()
            return
        # hide 才会从任务栏消失只留托盘（showMinimized 仍保留任务栏图标）
        self.hide()
        self._tray_manager.show()
        # 每次最小化到托盘都弹通知提示（发送失败由门面降级为仅记日志）
        self._tray_manager.show_minimize_hint()

    def _restore_from_tray(self) -> None:
        """从托盘恢复主窗口；托盘图标随恢复移除（下次最小化时再驻留）。"""
        if self.isFullScreen():
            self.showFullScreen()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self._tray_manager.hide()

    def prepare_shutdown(self) -> None:
        """收到应用退出通知后阻止关窗确认和再次请求 quit，停止接收新操作。"""
        self._force_quit = True
        self._quit_requested = True
        self.setEnabled(False)

    def _quit_application(self) -> None:
        """真正退出程序（托盘菜单「退出」调用）：用户意图已明确，不再询问。"""
        self._force_quit = True
        self._request_application_quit()

    def _request_application_quit(self) -> None:
        """请求退出事件循环（幂等）：冲刷待删除对象后调用 ``QApplication.quit()``。

        针对 macOS 退出链路的两项防护（Windows 不受影响、行为不变）：

        1. **幂等守卫**：macOS 上 ``quit()`` 经 ``NSApplication terminate:``
           实现，期间会重入 ``commitDataRequest`` 与主窗口 ``closeEvent``；
           重复调用 ``quit()`` 会形成嵌套 ``terminate:`` 提前走到 ``exit()``；
        2. **冲刷 DeferredDelete**：关闭确认框 ``CloseConfirmDialog.ask()``
           在 ``exec()`` 返回后 ``deleteLater()``，该 DeferredDelete 尚未处理
           即进入退出流程；macOS 上 ``terminate:`` 终点是 ``exit()``，残留
           待删除的对话框会在 C++ 静态析构阶段才被销毁——此时 Qt 的 GL 线程
           本地存储已析构，``QWindow`` 析构链（``QSurface::~QSurface`` →
           ``QOpenGLContext::currentContext``）空指针解引用导致 SIGSEGV。
           在 ``quit()`` 前冲刷可让对话框在 GL/TLS 存活时正常析构。
        """
        if self._quit_requested:
            return
        self._quit_requested = True
        app = QApplication.instance()
        if app is None:
            return
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.quit()

    def _activate_plugin_from_tray(self, plugin: IPlugin) -> None:
        """托盘插件子菜单点击：恢复主窗口并切换到指定插件。

        Args:
            plugin: 目标插件实例
        """
        self._restore_from_tray()
        self._on_skill_clicked(plugin)

    def _collect_running_plugins(self) -> List[Tuple[IPlugin, bool]]:
        """托盘「正在运行的插件」子菜单数据：已加载插件 + 当前激活标记。

        Returns:
            [(插件实例, 是否当前激活), ...]；查询异常记 WARNING 返回空列表
        """
        try:
            plugins = self.plugin_manager.get_all_plugins()
            return [(plugin, plugin is self._active_plugin) for plugin in plugins]
        except Exception as e:
            self._logger.warning(get_name(), f"收集已加载插件列表失败: {e}")
            return []

    def _collect_running_tasks(self) -> List[Tuple[str, str]]:
        """托盘「后台正在运行的任务」子菜单数据。

        合并一次性任务（RUNNING/PENDING）与运行中的长期任务。

        Returns:
            [(任务名, 所属插件名), ...]；查询异常记 WARNING 返回空列表
        """
        try:
            manager = BackgroundTaskManager._instance
            if manager is None:
                return []
            entries: List[Tuple[str, str]] = []
            for task in manager.get_all_tasks():
                if task.status in (TaskStatus.RUNNING, TaskStatus.PENDING):
                    entries.append((task.name, self._resolve_plugin_name(task.plugin_id)))
            for long_task in manager.get_long_running_tasks():
                # current_status 同时承载生命周期状态与插件自由文本，
                # 不能据文本判定运行态（背景：状态上报会覆盖 "running"），
                # 以运行时表为准
                if manager.is_long_task_running(long_task.task_id):
                    entries.append(
                        (long_task.name, self._resolve_plugin_name(long_task.plugin_id))
                    )
            return entries
        except Exception as e:
            self._logger.warning(get_name(), f"收集后台运行任务列表失败: {e}")
            return []

    def _resolve_plugin_name(self, plugin_id: str) -> str:
        """将任务记录的插件 UUID 解析为插件显示名。

        Args:
            plugin_id: 插件 UUID

        Returns:
            插件显示名；无法解析时回退为 UUID 本身，空 UUID 时为占位文案
        """
        plugin = self.plugin_manager.get_plugin_by_id(plugin_id)
        if plugin is not None:
            return plugin.plugin_name
        return plugin_id if plugin_id else tr("main_window", "tray.unknown_plugin")

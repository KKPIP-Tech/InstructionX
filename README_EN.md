<div align="center">

<img src="./assets/logo.png" alt="InstructionX Logo" width="100%">


**A PySide6-based plugin-oriented desktop application framework — LLM integration · Bidirectional MCP protocol support · Hot-swappable plugin system**

[![CI](https://github.com/KKPIP-Tech/InstructionX/actions/workflows/test.yml/badge.svg)](https://github.com/KKPIP-Tech/InstructionX/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/Python-3.14+-blue.svg)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/PySide6-6.12.0-green.svg)](https://doc.qt.io/qtforpython/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-lightgrey.svg)](#)
[![Version](https://img.shields.io/badge/Alpha-1.1.4%20CE-red.svg)](#)
[![License](https://img.shields.io/badge/License-AGPL--3.0%2B%20%2B%20%C2%A77%20Terms-blue.svg)](LICENSE)

[中文版](README.md) | English Version | [Version française](README_FR.md) | [Русская версия](README_RU.md)

</div>

---

## Introduction

InstructionX is a **plugin-oriented desktop application framework** built on PySide6. It unifies plugin hot-swapping, multi-provider LLM integration, bidirectional MCP protocol support, data persistence, and background task management into a single infrastructure, allowing users to freely compose tool plugins around their own workflows and build a personalized all-in-one Tools Cluster.

The framework itself ships no business functionality: every capability is plugged in as a plugin and distributed through the GitHub plugin-repository ecosystem. Developers can rapidly build and publish their own plugins on top of the framework's standardized plugin interfaces, dependency-injected service container, and the UIKit component library.

> This is an application project: it runs directly from source and is not distributed as a library.

## Screenshots

<!-- TODO: Application screenshots to be added. Place image files in assets/ (e.g. assets/screenshot-main.png) and replace this placeholder. -->

> Application screenshots coming soon.

## Core Features

### Plugin System

- **Lifecycle Management**: Hot-load / hot-unload / hot-reload plugins without restarting the application; uninstalling automatically cleans up associated data such as the plugin identity and language overrides
- **Installation & Updates**: Public and private GitHub repositories, multiple named PATs, explicit private-source warnings, Key rebinding after expiration, local zip installation, and GitHub Release upgrade/downgrade are supported
- **Versioning & Identity Governance**: Semantic plugin versions (alpha / beta / pre-release / release) and a per-plugin UUID identity; the installed-plugin registry records version / source / install time as the basis for upgrades and update checks; Python dependencies declared by plugins are installed automatically by the framework (uv first, pip as fallback)
- **Cross-Plugin Collaboration**: Declaring `service_api` automatically registers cross-plugin APIs and exposes them as MCP tools; plugins can also register tools directly with the LLM via `llm_tools`
- **Panel Organization**: The skills panel supports custom groups, folding, and mixed ordering; plugin UI state is cached when switching plugins and fully restored on return

### LLM Integration

- **Multi-Provider Support**: Five built-in provider presets — MiniMax, SiliconFlow, Zhipu GLM, Ollama, and OpenAI — plus an `openai-compatible` fallback adapter for zero-code integration with any OpenAI-compatible endpoint
- **Multi-Conversation Management**: Conversation creation / switching / persistence, with automatic context truncation based on token estimation when the window is exceeded (system prompt and recent messages are preserved)
- **Automated Tool Calling**: ToolCallExecutor automatically handles the multi-turn tool-calling loop (default `max_turns=5`); plugins only need to register their tools
- **Multimodal**: Image understanding (Vision), image generation, TTS voice synthesis, and Embedding support
- **Usage Statistics**: Per-conversation and global token consumption and cost estimation, with a built-in visualization panel (AI → Usage)

### Bidirectional MCP Protocol Support

- **MCP Server**: Automatically synchronizes APIs declared through plugin `service_api` as MCP tools over stdio and HTTP; Bearer authentication is optional on loopback and required for non-loopback HTTP listeners
- **MCP Client**: Connects to external MCP Servers and registers their tools into the local ToolRegistry for LLM invocation
- **Bidirectional Bridge**: MCPBridge automatically synchronizes the plugin API registry with the MCP Server

### Data Persistence

- **SQLite WAL + Explicit Transactions**: The default backend, resilient against unexpected interruptions; a JSON backend is available via environment variable
- **Dual Namespaces**: PRIVATE space is visible only within a plugin; PUBLIC space enables cross-plugin sharing
- **Pub/Sub**: Plugins can subscribe to data changes for reactive interactions; an in-memory cache reduces disk I/O

### Background Task System

- **Thread-Pool Async Tasks**: Four worker threads keep the UI responsive
- **Scheduled & Long-Running Tasks**: Fixed-interval recurring execution; long-running tasks support graceful shutdown and automatic restart
- **Task Persistence**: Task states survive restarts and are rebuilt automatically via the task factory mechanism

### Internationalization (i18n)

- **XML Language Files**: Both the framework and plugins follow a one-XML-file-per-language convention, with Chinese (default), English, Russian and French built in
- **Live Switching**: Switch the UI language instantly from the Edit → Language menu without restarting
- **Fallback Chain**: Entries missing in the current language automatically fall back to the default language
- **Per-Plugin Language Override**: Individual plugins may use a UI language different from the framework

### User Interface

- **InstructionX_UIKit Component Library**: 197 components + 13 layouts + 52 animations, including a native chart engine (direct Canvas + QRhi by default with explicit RHI fallback), a blueprint node graph, a VS Code-style code editor, the complete Iconoir icon set, and Mermaid rendering; three global theme modes (light / dark / auto) with design tokens that restyle in real time
- This software uses MiSans. UIKit registers its bundled fonts for the current process. Font Manager keeps user-installed fonts separate. See the [third-party notices](licenses/InstructionX_UIKit-THIRD-PARTY.md).
- **Font Manager**: Application-level font install / uninstall / preview (process-local, no writes to the system font directory), with automatic fallback to system fonts
- **System Tray**: The tray menu presents running plugins and background tasks in real time; closing the main window prompts a confirmation dialog offering exit or minimize-to-tray

## Quick Start

### Option A: TUI wizard (recommended for non-developers)

**Double-click** `setup.bat` (Windows) or `setup.command` (macOS).

The launcher is a thin PowerShell or Bash wrapper that starts the bundled Rust + Ratatui + Crossterm Setup binary. It needs
**neither Python nor any third-party package** — so it also works on a machine that has no Python at all:

```powershell
# Windows (command line, optional flags)
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1            # open the Chinese/English wizard
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1 -Check     # environment health report only
```

```bash
# macOS (command line, optional flags)
./setup.sh            # open the Chinese/English wizard
./setup.sh --check    # environment health report only
```

The wizard covers **install / repair, framework upgrade, environment management, health check,
cleanup & uninstall, and launching the app**, with plain-language hints, automatic preparation of
uv and Python 3.14, and a full log in `logs/tui_setup.log`.
Both platforms render exactly the same interface.
See [Setup Wizard](docs/tui-setup.md) (Chinese, with an English summary).

### Option B: manual setup (developers)

#### Requirements

- Windows 10 / 11 (primary target platform; macOS also runs, with some system integrations limited)
- Python 3.14 or higher
- [uv](https://docs.astral.sh/uv/) (Python virtual environment & dependency manager)

#### Install uv

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### Install Dependencies

The first run of `uv run main.py` automatically creates a virtual environment and syncs dependencies from `uv.lock`; you may also install them explicitly first:

```bash
uv venv
uv pip install -r requirements.txt
```

> Note: Do **not** use `uv sync` to repair an existing environment — it strictly reconciles to `uv.lock` and **removes** extra packages installed in the environment (e.g., plugin dependencies installed via the framework's DependencyManager, or test dependencies). For a **fresh** install (no `.venv` yet) you may use `uv sync --no-dev --no-install-project` (this is what the TUI wizard does).

#### Run

```bash
uv run main.py
```

The `data/` and `config/` directories are created automatically on first run.

## Plugin Ecosystem

InstructionX is a plugin framework and ships no built-in business plugins. Ways to obtain plugins:

- **GitHub Installation**: Menu "Edit → Install Plugin from GitHub..." — enter a plugin repository URL for one-click installation
- **Manual Installation**: Copy plugins obtained from third-party developers into the `custom_plugin/` directory

### Plugin Structure

Each plugin is a top-level subdirectory under `plugin/` (official) or `custom_plugin/` (third-party):

```
my_plugin/
├── entrance.py      # Required: Plugin entry, defines the IPlugin subclass
├── information.py   # Required: Plugin metadata (IPluginInfo subclass: version, icon, service_api, etc.)
├── service.py       # Required: Plugin service / public API layer
├── config/          # Required: Plugin configuration directory
├── text/            # Required: Language pack directory (<language-code>.xml, one file per language)
└── assets/          # Optional: Static assets directory
```

When `service_api` is provided and the service class name ends with `Service`, the framework automatically registers the cross-plugin API and syncs it as MCP tools.

### Plugin Metadata

A plugin repository describes each plugin via `IXPlugin.json`, where `name` and `description` support multi-language fields:

```json
{
    "id": "my-plugin",
    "name": {"zh": "我的插件", "en": "My Plugin"},
    "version": "release.1.0.0",
    "main": "entrance.py",
    "description": {"zh": "插件简介", "en": "Short description."},
    "author": "Your Name",
    "keywords": ["instructionx", "plugin"]
}
```

New plugin repositories use a root `IXRepo.json` index, including repositories that contain one plugin. Each plugin lives in a first-level subdirectory with its own `IXPlugin.json`. The installer still reads the legacy flattened single-plugin layout with a root `IXPlugin.json` for compatibility.

### Framework Services Available to Plugins

The framework automatically injects the `PluginServices` container when creating a plugin instance, giving plugins direct access to the framework's full infrastructure:

| Service | Description |
|---------|-------------|
| `services.llm_facade` | LLM plugin service facade: multi-conversation chat, tool calling, multimodal, usage statistics |
| `services.data_provider` | DataProvider data layer: PRIVATE / PUBLIC namespaces, pub/sub |
| `services.task_manager` | BackgroundTaskManager: async / scheduled / long-running tasks |
| `services.logger` | Logging interface (ILogger) |
| `services.mcp_manager` | MCP Server management: expose plugin APIs as MCP tools |
| `services.mcp_client` | MCP Client: connect to external MCP Servers |
| `services.font_manager` | Font manager: font resolution with fallback chains |
| `services.localization` | i18n facade (bound to the plugin UUID) |

### Minimal Plugin Example

```python
from core import IPlugin
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout

class MyPlugin(IPlugin):
    @property
    def plugin_name(self) -> str:
        """Name displayed in the skills panel"""
        return "My\nPlugin"

    @property
    def skill_description(self) -> str:
        return "This is a sample plugin"

    def _create_widget(self, parent=None, data_provider=None):
        """Create the plugin UI"""
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.addWidget(QLabel("Hello from MyPlugin!"))
        return widget
```

### Sample Plugins

The `plugin/` directory may contain local reference plugins such as [ui-demo](plugin/ui-demo). Other examples can be installed from their plugin repositories. See the [plugin index](docs/plugins/index.md) for details.

### Plugin Development Documentation

- [Plugin Development Guide (English)](Plugin-Development-Guide.md)
- [Plugin Development Guide (Chinese)](docs/core/plugin-system/plugin-development.md)
- [IPlugin Interface Details](docs/core/plugin-system/iplugin.md)
- [LLM Integration Guide](docs/plugins/llm-integration-guide.md)

## Documentation

Complete technical documentation (in Chinese) is available under [docs/](docs/README.md), covering:

- **Architecture**: [System Architecture Overview](docs/architecture/overview.md), [Module Dependencies](docs/architecture/module-dependencies.md)
- **Core Modules**: [Plugin System](docs/core/plugin-system/overview.md), [DataProvider](docs/core/data-provider/overview.md), [Background Tasks](docs/core/background-task/overview.md), [LLM Provider](docs/core/llm-provider/overview.md), [MCP Protocol](docs/core/mcp/overview.md), [i18n Subsystem](docs/core/i18n/overview.md), [Font Manager](docs/core/font-manager/overview.md)
- **UI**: [Main Window](docs/ui/main-window.md), [System Tray & Close Behavior](docs/ui/system-tray.md), [UIKit Theme System](docs/utils/uikit-theme.md)
- **API Reference**: [Full API Index](docs/api/full-reference.md)

## Project Structure

```
main.py            # Application entry point
core/              # Framework core: interfaces / plugin system / data layer / background tasks / LLM / MCP / fonts / i18n
ui/                # UI layer: main window / skills panel / work area / system tray / dialogs / InstructionX_UIKit
utils/             # Utility modules (logging, thread marshaling, etc.)
plugin/            # Official / sample plugins (for local development verification)
custom_plugin/     # Third-party plugin directory
scripts/           # Smoke / screenshot / demo scripts
test/              # pytest tests
docs/              # Technical documentation
config/            # Generated at runtime: configuration files
data/              # Generated at runtime: database, task states, fonts, etc.
logs/              # Generated at runtime: application logs
```

## Configuration & Data

The following files are generated at runtime; do not modify their structure manually:

| File | Purpose |
|------|---------|
| `config/llm_providers.json` | LLM provider instance configuration (API keys stored obfuscated) |
| `config/llm_models_cache.json` | Model list cache |
| `config/mcp_config.json` | MCP Server / Client configuration |
| `config/plugin_order.json` | Display order of ungrouped plugins |
| `config/plugin_groups.json` | User-defined plugin groups and panel ordering |
| `config/plugin_registry.json` | Installed plugin registry (basis for upgrade/downgrade) |
| `config/github_keys.json` | Metadata and DPAPI-encrypted credentials for multiple GitHub PATs |
| `config/i18n.json` | Framework language settings |
| `config/plugin_languages.json` | Per-plugin language overrides |
| `data/data.db` | Plugin data (SQLite + WAL) |
| `data/tasks.json` | Background task states |
| `data/llm_usage.json` | LLM usage records |
| `data/conversations.json` | LLM conversation persistence |
| `data/fonts/` | Framework-installed fonts and registry |
| `logs/application.log` | Application logs |

### Environment Variables

| Variable | Purpose |
|----------|---------|
| `INSTRUCTIONX_DATAPROVIDER_BACKEND` | Data layer backend: `sqlite` (default) / `json` |
| `INSTRUCTIONX_MCP_CONFIG` | Override the MCP configuration file path |
| `INSTRUCTIONX_GITHUB_TOKEN` | Legacy GitHub token entry; prefer DPAPI-protected keys in Edit → GitHub Key Management |
| `INSTRUCTIONX_LOG_DIR` | Override the log output directory |
| `INSTRUCTIONX_LOG_LEVEL` | Override the log level (`DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL`) |
| `DEVELOPMENT_MODE` | Development mode toggle |

## Testing & CI

```bash
pip install -e ".[test]"
python -m pytest test/ -q --tb=short -p no:cacheprovider
```

- CI runs on GitHub Actions (`windows-latest` + Python 3.14), triggered by pushes to `dev` / `main` and by all pull requests
- The `scripts/` directory provides offline smoke scripts for core paths (`smoke_*.py`), language-file completeness checks (`check_i18n_completeness.py`), MCP SDK smoke tests, and other standalone verification scripts

## Contributing & Support

- **Issue Reporting**: If you encounter problems or have feature suggestions, please file an [Issue](https://github.com/KKPIP-Tech/InstructionX/issues)
- **Contributing Code**: By submitting a contribution to this project, you agree to the [InstructionX Individual Contributor License Agreement (ICLA)](ICLA.md) — you retain copyright in your contributions while granting the Producer the licenses required for the dual licensing model (AGPL community edition + proprietary commercial editions)
- **Branch Conventions**: `dev` is the development branch (no test code), pytest test code lives exclusively on the `test` branch, and `main` is the release branch
- **Documentation Language**: Project documentation and code comments are primarily in Chinese

## Tech Stack

| Technology | Purpose | Version |
|------------|---------|---------|
| Python | Programming language | >= 3.14 |
| PySide6 | Qt GUI framework | 6.12.0 |
| mcp | MCP protocol (FastMCP) | >= 1.30.0, < 2 |
| requests / aiohttp | HTTP / async HTTP | >= 2.32 / >= 3.14.5 |
| meteorjson[orjson] | High-performance JSON serialization with an orjson-compatible API and a compatibility import layer for bundled Setup binaries | >= 3.13.0, < 4 |
| matplotlib | Usage statistics and UIKit MarkdownView LaTeX formula rendering | >= 3.11.1 |
| packaging | Plugin dependency version checking | >= 23.0 |
| qrcode[pil] | UIKit QRCodeView component | >= 7.4 |
| numpy | UIKit charts engine (large-data pipeline / downsampling) | >= 2.0 |
| InstructionX_UIKit | UI theme & component library | Built-in (alpha-v1.0.5) |

## License

InstructionX is open-source software, licensed under the **GNU AGPL v3** (or any later version), with two Additional Terms added pursuant to Section 7 of the AGPL:

- **Preservation of Attribution and Brand Notices** (§7b): Any copy or network-interactive version that includes the framework's user interface (the `./ui/` directory) must preserve the InstructionX name, logo, copyright notice, and product-identifying descriptions
- **Trademark Non-Grant** (§7e): This license grants no rights to use the InstructionX name or logo as trademarks

**Commercial licensing (dual licensing)** — a separate written commercial license is required for the following scenarios (contact dakuang2002@126.com):

1. Operating a closed-source SaaS / multi-tenant service (one tenant corresponds to one workspace)
2. Embedding InstructionX into a third-party commercial product or platform (without complying with copyleft obligations)
3. Using InstructionX as the backend service of a third-party SaaS / platform (without complying with copyleft obligations)
4. White-label use: removing, altering, or replacing the framework's logo, name, copyright notices, or product-identifying descriptions
5. Selling bulk bundles of the framework together with plugins (whether or not the bundled work's source code is made available)

Plugins developed independently that interact with the framework solely through its published plugin interfaces are independent works, licensed at their authors' discretion.

See [LICENSE](LICENSE) for the complete terms.

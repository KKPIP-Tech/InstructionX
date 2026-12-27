# 第三方项目致谢 / Third-Party Notices

InstructionX 嵌入 [InstructionX_UIKit alpha-v1.0.5](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/alpha-v1.0.5) 的组件包。上游源码按 **GPL-3.0-only** 发布，[GPL v3 全文](QtCanvasPainter-GPL-3.0.txt)与下文 Qt Canvas Painter 共用。框架授权见 [LICENSE](../LICENSE)。各第三方项目与字体保留各自许可。

**本软件使用了 MiSans 字体。** MiSans Global 由小米联合蒙纳、汉仪制作，许可方为小米科技有限责任公司。[官方许可协议](https://hyperos.mi.com/font/zh/download/)和[常见问题](https://hyperos.mi.com/font/zh/faq/)说明了嵌入、署名以及对改编和单独分发的限制。随组件包保留 `ui/InstructionX_UIKit/resources/uikit.rcc`，其中有 12 套可变字体和 L3 常规字重。请保留原始资源及应用中的署名。

## 1. Iconoir

- 项目：Iconoir
- 来源：<https://github.com/iconoir-icons/iconoir>
- 官网：<https://iconoir.com/>
- 版本：**v7.12.1**
- 许可证：**MIT License**
- 版权：Copyright (c) 2021 Luca Burgio
- 在项目中的用途：`InstructionX_UIKit/icons.py` 的主图标来源。项目内置完整的 Iconoir v7.12.1 图标集：**1,383 个 Regular + 288 个 Solid = 1,671 个 SVG**，运行时用主题颜色替换 `currentColor` 后通过 QtSvg 渲染。

图标名统一使用 Iconoir 原名，不再保留 UIKit 早期手绘图标名映射；也可以使用 `get_icon("iconoir:<原名>")` 显式入口。

完整图标列表可通过 `icon_names()` 和 `search_icons()` 获取。

Iconoir 与内置的 [Mermaid](https://github.com/mermaid-js/mermaid/blob/develop/LICENSE) 分别适用下列 MIT 许可和各自的版权声明。

```text
MIT License

Iconoir: Copyright (c) 2021 Luca Burgio
Mermaid: Copyright (c) 2014 - 2026 Knut Sveidqvist

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 2. 运行时依赖

Python 运行依赖由 `pyproject.toml` 和 `requirements.txt` 声明。Mermaid JavaScript 随组件包提供。

| 项目 | 许可证 | 来源 | 用途 |
|---|---|---|---|
| Qt for Python / PySide6 | LGPL-3.0 / GPL-3.0 / 商业许可（按 Qt 授权方式） | <https://doc.qt.io/qtforpython/> | GUI 基座、QtSvg、QtWebEngine |
| qrcode | BSD-3-Clause | <https://github.com/lincolnloop/python-qrcode> | QRCodeView |
| Pillow | HPND | <https://python-pillow.org/> | 图片编码 / QRCode 依赖 |
| matplotlib | PSF-based（Matplotlib License） | <https://matplotlib.org/> | MarkdownView 的 LaTeX 公式渲染 |
| numpy | BSD-3-Clause | <https://numpy.org/> | 图表引擎的大规模数据管线 |
| Mermaid | MIT | <https://github.com/mermaid-js/mermaid> | MarkdownView 的 Mermaid 图表渲染（内置 `mermaid.min.js`） |

## 3. Canvas GPU 绘制模块

- 项目：Qt Canvas Painter（`PySide6.QtCanvasPainter`）
- 来源：<https://doc.qt.io/qt-6/qtcanvaspainter-module.html>，由公开 PySide6 安装包提供，本项目不编写或分发额外原生插件。
- 项目固定使用 **PySide6 6.12.0**。升级须重新验证 Canvas 和图形后端。
- 许可证：**GPL-3.0-only 或 Qt 商业许可**，本项目按所有者确认选择 **GPLv3**，不得误写为 LGPL。许可说明见 <https://doc.qt.io/qt-6/zh/licensing.html>。
- 用途：`QCanvasPainterWidget`、`QCanvasPainter`、`QCanvasPath` 与 QRhi 原生图元绘制，用于替代真实窗口中逐帧 QPainter 全帧快照。
- 内部依赖：Qt 该模块使用 NanoVG；Qt 官方第三方清单见 <https://doc.qt.io/qt-6/licenses-used-in-qt.html>。本项目不单独引入 NanoVG 包。

## 4. 离线着色器

组件包提供 38 个预编译的 `.qsb` 资源，来自上游使用 [Qt Shader Tools](https://doc.qt.io/qt-6/qtshadertools-index.html) 生成的折线、仪表与医疗视口着色器。原有资源使用 PySide6 6.11.1 工具生成，部分三维着色器已由上游使用 6.12.0 重新生成。运行时通过 QShader 和 QRhi 读取。源码和生成信息见[上游第三方说明](https://github.com/KKPIP-Tech/InstructionX_UIKit/blob/alpha-v1.0.5/THIRD-PARTY.md)。本项目不分发离线编译工具。

## 5. 维护约定

- 新增图标、字体、示例代码或其他第三方资产时，在本文件补充来源、版本、许可证和用途。
- 若第三方资产要求保留版权声明，必须同时保留其完整许可证文本。
- 升级 Iconoir 时，请更新 `InstructionX_UIKit/iconoir_icons.py` 的版本号、SVG 资产和本文件对应章节。
- 本文件是致谢与许可证清单，不构成法律意见；发布前请按实际分发形态复核依赖许可证。

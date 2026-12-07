"""界面主题：颜色常量与全局 QSS 样式表。"""

from __future__ import annotations

# ---- 配色（深色主题）----
BG = "#141518"            # 窗口背景
SURFACE = "#1d1f24"      # 卡片 / 输入框背景
SURFACE_HOVER = "#262930"
SURFACE_ACTIVE = "#2d313a"
BORDER = "#2f333b"
TEXT = "#e8e9ec"
TEXT_MUTED = "#9aa0ab"
TEXT_FAINT = "#6b7280"
ACCENT = "#ef5b7a"       # 主题色（按钮、书签）
ACCENT_HOVER = "#ff708d"
ACCENT_PRESSED = "#d9486a"
DANGER = "#e5484d"
SUCCESS = "#3dd68c"
READER_BG = "#0e0f11"

FONT_FAMILY = "Microsoft YaHei UI, Microsoft YaHei, Segoe UI, Noto Sans CJK SC, sans-serif"


def build_qss() -> str:
    return f"""
    * {{
        font-family: {FONT_FAMILY};
        font-size: 14px;
        color: {TEXT};
    }}
    QMainWindow, QDialog {{
        background: {BG};
    }}
    QWidget#Sidebar {{
        background: #0f1013;
        border-right: 1px solid #22252b;
    }}
    QWidget#PageRoot {{
        background: {BG};
    }}
    QWidget#Card {{
        background: {SURFACE};
        border: 1px solid {BORDER};
        border-radius: 14px;
    }}
    QLabel#PageTitle {{
        font-size: 24px;
        font-weight: 600;
    }}
    QLabel#SectionTitle {{
        font-size: 16px;
        font-weight: 600;
    }}
    QLabel#Muted {{
        color: {TEXT_MUTED};
    }}
    QLabel#Faint {{
        color: {TEXT_FAINT};
        font-size: 12px;
    }}
    QLabel#Badge {{
        color: {TEXT_MUTED};
        font-size: 12px;
        background: {SURFACE_ACTIVE};
        border-radius: 9px;
        padding: 2px 8px;
    }}
    QLabel#HeroTitle {{
        font-size: 26px;
        font-weight: 700;
    }}
    QLabel#Danger {{
        color: {DANGER};
    }}

    /* ---- 按钮 ---- */
    QPushButton {{
        background: {SURFACE_ACTIVE};
        border: 1px solid {BORDER};
        border-radius: 10px;
        padding: 8px 18px;
    }}
    QPushButton:hover {{
        background: #353a45;
    }}
    QPushButton:pressed {{
        background: #3b414d;
    }}
    QPushButton:disabled {{
        color: {TEXT_FAINT};
        background: {SURFACE};
    }}
    QPushButton#Primary {{
        background: {ACCENT};
        border: none;
        color: white;
        font-weight: 600;
        padding: 10px 22px;
    }}
    QPushButton#Primary:hover {{
        background: {ACCENT_HOVER};
    }}
    QPushButton#Primary:pressed {{
        background: {ACCENT_PRESSED};
    }}
    QPushButton#Primary:disabled {{
        background: #4a3a40;
        color: #9c8a90;
    }}
    QPushButton#Ghost {{
        background: transparent;
        border: 1px solid transparent;
        color: {TEXT_MUTED};
    }}
    QPushButton#Ghost:hover {{
        color: {TEXT};
        background: {SURFACE_HOVER};
    }}
    QPushButton#Danger {{
        color: {DANGER};
        background: transparent;
        border: 1px solid {BORDER};
    }}
    QPushButton#Danger:hover {{
        background: rgba(229, 72, 77, 0.12);
    }}
    QPushButton#Nav {{
        background: transparent;
        border: none;
        border-radius: 12px;
        padding: 10px 4px;
        color: {TEXT_MUTED};
        font-size: 12px;
    }}
    QPushButton#Nav:hover {{
        background: {SURFACE};
        color: {TEXT};
    }}
    QPushButton#Nav:checked {{
        background: {SURFACE_ACTIVE};
        color: {TEXT};
    }}
    QPushButton#Chip {{
        background: {SURFACE_ACTIVE};
        border: 1px solid {BORDER};
        border-radius: 13px;
        padding: 4px 12px;
        font-size: 13px;
    }}
    QPushButton#Chip:hover {{
        border-color: {ACCENT};
        color: {ACCENT_HOVER};
    }}
    QPushButton#Icon {{
        background: transparent;
        border: none;
        padding: 6px;
        border-radius: 8px;
    }}
    QPushButton#Icon:hover {{
        background: {SURFACE_HOVER};
    }}

    /* ---- 输入框 ---- */
    QLineEdit {{
        background: {SURFACE};
        border: 1px solid {BORDER};
        border-radius: 10px;
        padding: 9px 14px;
        selection-background-color: {ACCENT};
    }}
    QLineEdit:focus {{
        border-color: {ACCENT};
    }}
    QLineEdit#SearchBox {{
        padding: 12px 16px;
        font-size: 15px;
        border-radius: 12px;
    }}
    QCheckBox, QRadioButton {{
        spacing: 8px;
        background: transparent;
    }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {BORDER};
        background: {SURFACE};
        border-radius: 4px;
    }}
    QRadioButton::indicator {{
        border-radius: 8px;
    }}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
        background: {ACCENT};
        border-color: {ACCENT};
    }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
        border-color: {ACCENT};
    }}

    /* ---- 列表 ---- */
    QListWidget {{
        background: transparent;
        border: none;
        outline: none;
    }}
    QListWidget::item {{
        border: none;
    }}
    QListWidget::item:selected {{
        background: transparent;
    }}
    QProgressBar {{
        background: {SURFACE_ACTIVE};
        border: none;
        border-radius: 4px;
        height: 8px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        background: {ACCENT};
        border-radius: 4px;
    }}

    /* ---- 滚动条 ---- */
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: #3a3f49;
        border-radius: 3px;
        min-height: 40px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #4a505b;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: #3a3f49;
        border-radius: 3px;
        min-width: 40px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: none;
        width: 0;
    }}
    QScrollArea {{
        background: transparent;
        border: none;
    }}
    QMenu {{
        background: {SURFACE};
        border: 1px solid {BORDER};
        border-radius: 8px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: {SURFACE_ACTIVE};
    }}
    QToolTip {{
        background: {SURFACE_ACTIVE};
        color: {TEXT};
        border: 1px solid {BORDER};
        padding: 6px 8px;
    }}
    QFileDialog {{
        background: {BG};
    }}
    """

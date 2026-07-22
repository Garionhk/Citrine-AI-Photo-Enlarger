"""Black + orange (citrine) theme for the whole app.

One place for the palette; QSS is generated from it so accents stay consistent.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


class Palette:
    # near-black backgrounds
    BG = "#0E0E11"
    BG_ELEV = "#16161B"       # panels / cards
    SURFACE = "#1C1C22"       # inputs, list rows
    SURFACE_HOVER = "#24242C"
    BORDER = "#2C2C34"
    BORDER_STRONG = "#3A3A44"

    # text
    TEXT = "#F3F3F5"
    TEXT_MUTED = "#9A9AA6"
    TEXT_DISABLED = "#5A5A64"

    # citrine orange accent
    ORANGE = "#FF7A18"
    ORANGE_HOVER = "#FF9139"
    ORANGE_PRESSED = "#E56405"
    ORANGE_DIM = "#3A2410"      # tinted fill behind selected chips
    ORANGE_GLOW = "#FFB066"

    # semantics
    OK = "#3DD68C"
    WARN = "#FFC24B"
    ERROR = "#FF5C5C"


def apply_theme(app: QApplication) -> None:
    """Set a dark Fusion palette + QSS so native widgets also read dark."""
    app.setStyle("Fusion")
    pal = QPalette()
    c = Palette
    pal.setColor(QPalette.Window, QColor(c.BG))
    pal.setColor(QPalette.WindowText, QColor(c.TEXT))
    pal.setColor(QPalette.Base, QColor(c.SURFACE))
    pal.setColor(QPalette.AlternateBase, QColor(c.BG_ELEV))
    pal.setColor(QPalette.Text, QColor(c.TEXT))
    pal.setColor(QPalette.Button, QColor(c.SURFACE))
    pal.setColor(QPalette.ButtonText, QColor(c.TEXT))
    pal.setColor(QPalette.Highlight, QColor(c.ORANGE))
    pal.setColor(QPalette.HighlightedText, QColor("#12100C"))
    pal.setColor(QPalette.ToolTipBase, QColor(c.BG_ELEV))
    pal.setColor(QPalette.ToolTipText, QColor(c.TEXT))
    pal.setColor(QPalette.PlaceholderText, QColor(c.TEXT_MUTED))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(c.TEXT_DISABLED))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c.TEXT_DISABLED))
    app.setPalette(pal)
    app.setStyleSheet(build_qss())


def build_qss() -> str:
    c = Palette
    return f"""
    * {{
        font-family: "Segoe UI", "Microsoft JhengHei UI", "Noto Sans TC", sans-serif;
        font-size: 13px;
        color: {c.TEXT};
        outline: none;
    }}
    QMainWindow, QDialog {{ background: {c.BG}; }}

    /* Cards / panels */
    QFrame#Card {{
        background: {c.BG_ELEV};
        border: 1px solid {c.BORDER};
        border-radius: 12px;
    }}
    QLabel#SectionTitle {{
        color: {c.TEXT};
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#Muted {{ color: {c.TEXT_MUTED}; }}
    QLabel#H1 {{ font-size: 20px; font-weight: 700; }}
    QLabel#Subtle {{ color: {c.TEXT_MUTED}; font-size: 12px; }}
    QLabel#AccentDot {{ color: {c.ORANGE}; font-size: 20px; font-weight: 800; }}

    /* Default buttons */
    QPushButton {{
        background: {c.SURFACE};
        border: 1px solid {c.BORDER_STRONG};
        border-radius: 8px;
        padding: 7px 14px;
        color: {c.TEXT};
    }}
    QPushButton:hover {{ background: {c.SURFACE_HOVER}; border-color: {c.ORANGE}; }}
    QPushButton:pressed {{ background: {c.BG}; }}
    QPushButton:disabled {{ color: {c.TEXT_DISABLED}; border-color: {c.BORDER}; }}

    /* Primary (orange) button */
    QPushButton#Primary {{
        background: {c.ORANGE};
        border: 1px solid {c.ORANGE};
        color: #17130C;
        font-weight: 700;
        padding: 9px 20px;
    }}
    QPushButton#Primary:hover {{ background: {c.ORANGE_HOVER}; border-color: {c.ORANGE_HOVER}; }}
    QPushButton#Primary:pressed {{ background: {c.ORANGE_PRESSED}; }}
    QPushButton#Primary:disabled {{ background: {c.SURFACE}; color: {c.TEXT_DISABLED}; border-color: {c.BORDER}; }}

    /* Ghost / danger */
    QPushButton#Danger:hover {{ border-color: {c.ERROR}; color: {c.ERROR}; }}

    /* Segmented / chip toggle buttons */
    QPushButton#Chip {{
        background: {c.SURFACE};
        border: 1px solid {c.BORDER};
        border-radius: 8px;
        padding: 8px 14px;
        color: {c.TEXT_MUTED};
    }}
    QPushButton#Chip:hover {{ border-color: {c.BORDER_STRONG}; color: {c.TEXT}; }}
    QPushButton#Chip:checked {{
        background: {c.ORANGE_DIM};
        border: 1px solid {c.ORANGE};
        color: {c.ORANGE_GLOW};
        font-weight: 600;
    }}

    /* Inputs */
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {c.SURFACE};
        border: 1px solid {c.BORDER_STRONG};
        border-radius: 8px;
        padding: 6px 10px;
        selection-background-color: {c.ORANGE};
        selection-color: #17130C;
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border-color: {c.ORANGE};
    }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox::down-arrow {{
        image: none;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {c.TEXT_MUTED};
        margin-right: 8px;
    }}
    QComboBox QAbstractItemView {{
        background: {c.BG_ELEV};
        border: 1px solid {c.BORDER_STRONG};
        selection-background-color: {c.ORANGE_DIM};
        selection-color: {c.ORANGE_GLOW};
        outline: none;
    }}

    /* Checkboxes */
    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px;
        border: 1px solid {c.BORDER_STRONG};
        border-radius: 5px;
        background: {c.SURFACE};
    }}
    QCheckBox::indicator:hover {{ border-color: {c.ORANGE}; }}
    QCheckBox::indicator:checked {{
        background: {c.ORANGE};
        border-color: {c.ORANGE};
        image: none;
    }}

    /* Sliders */
    QSlider::groove:horizontal {{
        height: 5px; border-radius: 2px; background: {c.SURFACE};
    }}
    QSlider::sub-page:horizontal {{ background: {c.ORANGE}; border-radius: 2px; }}
    QSlider::handle:horizontal {{
        background: {c.ORANGE}; width: 15px; height: 15px;
        margin: -6px 0; border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{ background: {c.ORANGE_HOVER}; }}

    /* Progress bar */
    QProgressBar {{
        background: {c.SURFACE};
        border: none; border-radius: 5px;
        height: 8px; text-align: center; color: transparent;
    }}
    QProgressBar::chunk {{ background: {c.ORANGE}; border-radius: 5px; }}

    /* Lists (batch queue) */
    QListWidget {{
        background: {c.SURFACE};
        border: 1px solid {c.BORDER};
        border-radius: 8px;
        padding: 4px;
    }}
    QListWidget::item {{ border-radius: 6px; padding: 2px; }}
    QListWidget::item:selected {{ background: {c.ORANGE_DIM}; }}

    /* Scrollbars */
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{
        background: {c.BORDER_STRONG}; border-radius: 5px; min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {c.ORANGE}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {c.BORDER_STRONG}; border-radius: 5px; min-width: 30px; }}
    QScrollBar::handle:horizontal:hover {{ background: {c.ORANGE}; }}

    /* Status bar */
    QStatusBar {{ background: {c.BG_ELEV}; border-top: 1px solid {c.BORDER}; color: {c.TEXT_MUTED}; }}
    QStatusBar::item {{ border: none; }}

    /* Tooltips */
    QToolTip {{
        background: {c.BG_ELEV};
        color: {c.TEXT};
        border: 1px solid {c.ORANGE};
        border-radius: 6px;
        padding: 5px 8px;
    }}

    /* Group box */
    QGroupBox {{
        border: 1px solid {c.BORDER};
        border-radius: 10px;
        margin-top: 14px;
        padding-top: 8px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px; padding: 0 6px;
        color: {c.ORANGE};
        font-weight: 600;
    }}
    """

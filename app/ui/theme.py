"""Application design system: Park UI tokens rendered as one Qt stylesheet.

Newsletter Studio's chrome follows Park UI (https://github.com/chakra-ui/park-ui,
MIT licence): the Radix-based ``purple`` accent with ``mauve`` greys, Park UI's
radii (l1 2px, l2 4px, l3 6px), sizes (sm 36px, xs 32px), text styles (sm 14/20,
xs 12/18, label medium) and the component recipes for buttons (solid,
outline, subtle, plain), inputs, menus, dialogs, tabs, tree view, tables,
badges, tooltips and toasts. Only the tokens and the visual recipes are used:
no web code, so the application stays native and fully offline.

The printed newsletter is never styled from here; its colours come from the
issue palette (``config/themes``).
"""
from __future__ import annotations

# -- colour scales (light mode), from packages/preset/src/theme/colors/*.ts
PURPLE = {1: "#fefcfe", 2: "#fbf7fe", 3: "#f7edfe", 4: "#f2e2fc", 5: "#ead5f9", 6: "#e0c4f4", 7: "#d1afec",
          8: "#be93e4", 9: "#8e4ec6", 10: "#8347b9", 11: "#8145b5", 12: "#402060"}
PURPLE_A = {2: "rgba(128,0,224,0.031)", 3: "rgba(142,0,241,0.071)", 4: "rgba(141,0,229,0.114)",
            5: "rgba(128,0,219,0.165)", 6: "rgba(122,1,208,0.231)", 7: "rgba(109,0,195,0.314)"}
MAUVE = {1: "#fdfcfd", 2: "#faf9fb", 3: "#f2eff3", 4: "#eae7ec", 5: "#e3dfe6", 6: "#dbd8e0", 7: "#d0cdd7",
         8: "#bcbac7", 9: "#8e8c99", 10: "#84828e", 11: "#65636d", 12: "#211f26"}
MAUVE_A = {2: "rgba(43,0,85,0.024)", 3: "rgba(48,0,64,0.063)", 4: "rgba(32,0,54,0.094)",
           5: "rgba(32,0,56,0.125)", 6: "rgba(20,0,53,0.153)"}
GREEN = {3: "#e6f6eb", 6: "#adddc0", 9: "#30a46c", 11: "#218358"}
AMBER = {2: "#fefbe9", 3: "#fff7c2", 6: "#f3d673", 9: "#ffc53d", 11: "#ab6400"}
RED = {3: "#feebec", 6: "#fdbdbe", 9: "#e5484d", 11: "#ce2c31"}

# -- semantic tokens (Park UI names)
T = {
    "canvas": MAUVE[1], "surface": "#ffffff", "surface.hover": MAUVE[2], "surface.active": MAUVE[3],
    "fg.default": MAUVE[12], "fg.muted": MAUVE[11], "fg.subtle": MAUVE[10],
    "border": MAUVE[4], "border.outline": MAUVE[6], "border.hover": MAUVE[7],
    "accent.solid": PURPLE[9], "accent.solid.hover": PURPLE[10], "accent.fg": PURPLE[11],
    "accent.subtle": PURPLE[3], "accent.subtle.hover": PURPLE[4], "accent.subtle.active": PURPLE[5],
    "accent.border": PURPLE[7], "accent.text": PURPLE[11],
    "workspace": MAUVE[3],  # the grey around the pages
    "success": GREEN[11], "success.bg": GREEN[3], "success.dot": GREEN[9],
    "warning": AMBER[11], "warning.bg": AMBER[2], "warning.border": AMBER[6], "warning.dot": AMBER[9],
    "error": RED[11], "error.bg": RED[3], "error.dot": RED[9],
    "excluded.dot": MAUVE[8],
    "tooltip": MAUVE[12],
}
RADII = {"l1": 2, "l2": 4, "l3": 6}
FONT_PX = {"xs": 12, "sm": 14, "md": 16, "lg": 18, "xl": 20, "2xl": 24}

# sidebar / status dots
STATUS_COLOUR = {"ready": T["success.dot"], "missing": T["error.dot"], "partial": T["warning.dot"],
                 "review": T["warning.dot"], "excluded": T["excluded.dot"]}
STATUS_TEXT_COLOUR = {"ok": T["success"], "warn": T["warning"], "error": T["error"], "muted": T["fg.muted"]}


def _icon(name: str) -> str:
    from ..paths import assets_dir
    return (assets_dir() / "ui" / f"{name}.svg").as_posix()


def qss() -> str:
    """The whole application stylesheet."""
    t, r, f = T, RADII, FONT_PX
    down, up = _icon("chevron-down"), _icon("chevron-up")
    return f"""
* {{ font-family: "Geist", "Segoe UI", system-ui, sans-serif; font-size: {f['sm']}px; color: {t['fg.default']}; }}
QMainWindow, QDialog, QWidget#start, QWidget#workspace {{ background: {t['canvas']}; }}
QToolTip {{ background: {t['tooltip']}; color: #ffffff; border: none; border-radius: {r['l2']}px;
            padding: 6px 8px; font-size: {f['xs']}px; font-weight: 600; }}

/* Text styles */
QLabel#h1, QLabel#title {{ font-size: {f['2xl']}px; font-weight: 600; color: {t['fg.default']}; }}
QLabel#h2 {{ font-size: {f['lg']}px; font-weight: 600; color: {t['fg.default']}; margin-top: 6px; }}
QLabel#muted, QLabel#sub, QLabel#foot, QLabel#saved {{ color: {t['fg.muted']}; }}
QLabel#ok {{ color: {t['success']}; }}
QLabel#warn {{ color: {t['warning']}; }}
QLabel#error {{ color: {t['error']}; }}
QLabel#section {{ font-size: {f['xs']}px; font-weight: 600; color: {t['fg.muted']}; }}
QLabel#identity {{ font-weight: 600; color: {t['fg.default']}; }}
QLabel#notice {{ background: {t['warning.bg']}; color: {t['warning']}; border-bottom: 1px solid {t['warning.border']};
                 padding: 8px 16px; }}
QLabel#status {{ color: {t['fg.muted']}; font-size: {f['xs']}px; }}

/* Button: outline (default), solid (primary), plain (toolbar), subtle */
QPushButton {{ background: {t['surface']}; color: {t['fg.default']}; border: 1px solid {t['border.outline']};
               border-radius: {r['l2']}px; padding: 0 12px; min-height: 34px; font-weight: 600; }}
QPushButton:hover {{ background: {t['surface.hover']}; border-color: {t['border.hover']}; }}
QPushButton:pressed {{ background: {t['surface.active']}; }}
QPushButton:focus {{ border-color: {t['accent.solid']}; }}
QPushButton:disabled {{ color: {t['fg.subtle']}; background: {t['surface.hover']}; border-color: {t['border']}; }}
QPushButton#primary, QPushButton#generate {{ background: {t['accent.solid']}; color: #ffffff;
                                              border: 1px solid {t['accent.solid']}; }}
QPushButton#primary:hover, QPushButton#generate:hover {{ background: {t['accent.solid.hover']};
                                                          border-color: {t['accent.solid.hover']}; }}
QPushButton#primary:disabled, QPushButton#generate:disabled {{ background: {PURPLE[7]}; border-color: {PURPLE[7]};
                                                                color: #ffffff; }}
QPushButton#plain {{ background: {t['surface']}; }}
QPushButton#big {{ min-height: 72px; padding: 12px 18px; font-size: {f['md']}px; text-align: left; }}

QToolButton {{ background: transparent; border: none; border-radius: {r['l2']}px; padding: 6px 8px;
               color: {t['fg.default']}; font-weight: 600; }}
QToolButton:hover {{ background: {MAUVE_A[3]}; }}
QToolButton:pressed {{ background: {MAUVE_A[4]}; }}
QToolButton:checked {{ background: {t['accent.subtle']}; color: {t['accent.fg']}; }}
QToolButton:disabled {{ color: {MAUVE[8]}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

/* Inputs: outline variant, focus ring in the accent colour */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox, QDateEdit {{
    background: {t['surface']}; border: 1px solid {t['border.outline']}; border-radius: {r['l2']}px;
    padding: 6px 10px; min-height: 22px; selection-background-color: {t['accent.subtle.active']};
    selection-color: {t['fg.default']}; }}
QLineEdit:hover, QPlainTextEdit:hover, QSpinBox:hover, QComboBox:hover {{ border-color: {t['border.hover']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {t['accent.solid']}; }}
QLineEdit:disabled, QComboBox:disabled {{ background: {t['surface.hover']}; color: {t['fg.subtle']}; }}
QComboBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url("{down}"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border.outline']};
                               border-radius: {r['l3']}px; padding: 4px; outline: 0;
                               selection-background-color: {t['surface.hover']}; selection-color: {t['fg.default']}; }}
QSpinBox {{ padding-left: 10px; padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 20px; subcontrol-origin: border; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-arrow {{ image: url("{up}"); width: 12px; height: 12px; }}
QSpinBox::down-arrow {{ image: url("{down}"); width: 12px; height: 12px; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {t['border.hover']};
                                                 background: {t['surface']}; }}
QCheckBox::indicator {{ border-radius: {r['l1'] + 1}px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {t['accent.solid']};
                                                                 border-color: {t['accent.solid']}; }}

/* Menu (surface, l3 radius, items l2) */
QMenu {{ background: {t['surface']}; border: 1px solid {t['border.outline']}; border-radius: {r['l3']}px; padding: 4px; }}
QMenu::item {{ padding: 8px 12px; border-radius: {r['l2']}px; min-height: 20px; color: {t['fg.default']}; }}
QMenu::item:selected {{ background: {t['surface.hover']}; }}
QMenu::item:disabled {{ color: {t['fg.subtle']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 2px; }}
QMenu::icon {{ padding-left: 6px; }}

/* Tabs: line variant */
QTabWidget::pane {{ border: none; border-top: 1px solid {t['border']}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t['fg.muted']}; padding: 9px 14px; font-weight: 600;
                border: none; border-bottom: 2px solid transparent; margin-right: 4px; }}
QTabBar::tab:hover {{ color: {t['fg.default']}; }}
QTabBar::tab:selected {{ color: {t['accent.fg']}; border-bottom: 2px solid {t['accent.solid']}; }}

/* Group box as a Park UI card (outline) */
QGroupBox {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: {r['l3']}px;
             margin-top: 22px; padding: 16px 14px 12px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 4px; top: 2px; padding: 0 2px; color: {t['fg.default']}; }}

/* Tables (Park UI table: muted xs semibold header, row dividers, no grid) */
QTableWidget, QTableView, QListWidget, QTreeWidget {{ background: {t['surface']}; border: 1px solid {t['border']};
    border-radius: {r['l3']}px; gridline-color: {t['border']}; outline: 0;
    selection-background-color: {t['accent.subtle']}; selection-color: {t['fg.default']}; alternate-background-color: {t['surface.hover']}; }}
QTableWidget::item, QTableView::item {{ padding: 6px 8px; border-bottom: 1px solid {t['border']}; }}
QTableWidget::item:selected, QTableView::item:selected {{ background: {t['accent.subtle']}; color: {t['fg.default']}; }}
QHeaderView::section {{ background: {t['surface.hover']}; color: {t['fg.muted']}; font-size: {f['xs']}px; font-weight: 600;
                        border: none; border-bottom: 1px solid {t['border']}; padding: 8px; }}
QTableCornerButton::section {{ background: {t['surface.hover']}; border: none; }}
QListWidget::item {{ padding: 8px 10px; border-radius: {r['l2']}px; }}
QListWidget::item:hover {{ background: {t['surface.hover']}; }}
QListWidget::item:selected {{ background: {t['accent.subtle']}; color: {t['accent.text']}; }}
QListWidget#steps {{ background: {t['surface.hover']}; border: none; border-right: 1px solid {t['border']}; border-radius: 0; padding: 6px; }}

/* Tree view (section list): muted medium items, accent text when selected */
QTreeWidget#sections {{ background: transparent; border: none; border-radius: 0; padding: 0; }}
QTreeWidget#sections::item {{ padding: 6px 6px; border-radius: 6px; color: {t['fg.default']}; }}
QTreeWidget#sections::item:hover {{ background: {MAUVE_A[3]}; color: {t['fg.default']}; }}
QTreeWidget#sections::item:selected {{ background: {t['accent.subtle']}; color: {t['accent.text']}; font-weight: 600; }}
QTreeWidget#sections::branch {{ background: transparent; }}

/* Workspace chrome */
QToolButton#brandmark {{ background: {t['accent.solid']}; color: #ffffff; border-radius: 8px; font-size: 15px;
                         font-weight: 700; min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; padding: 0; }}
QToolButton#brandmark:hover {{ background: {t['accent.solid.hover']}; }}
QToolButton#crumb {{ color: {t['fg.muted']}; font-weight: 500; padding: 6px 6px; }}
QToolButton#crumb:hover {{ color: {t['fg.default']}; background: {MAUVE_A[3]}; }}
QLabel#crumbsep {{ color: {MAUVE[8]}; padding: 0 2px; }}
QToolButton#crumbcurrent {{ font-size: {f['md']}px; font-weight: 600; padding: 6px 8px; }}
QLabel#chip {{ background: {MAUVE_A[3]}; color: {t['fg.muted']}; border-radius: {r['l2']}px; padding: 3px 8px;
               font-family: "Geist Mono"; font-size: {f['xs']}px; font-weight: 500; }}
QLabel#saved {{ color: {t['success']}; font-size: {f['xs']}px; font-weight: 500; }}
QToolButton#iconbutton {{ padding: 7px; border-radius: 8px; color: {t['fg.muted']}; font-weight: 500; }}
QToolButton#iconbutton:hover {{ background: {MAUVE_A[3]}; color: {t['fg.default']}; }}
QToolButton#iconbutton:checked {{ background: {t['accent.subtle']}; color: {t['accent.fg']}; }}
QToolButton#chipbutton {{ border: 1px solid {t['border.outline']}; border-radius: 8px; padding: 6px 10px; font-weight: 500;
                          background: {t['surface']}; }}
QToolButton#chipbutton:hover {{ border-color: {t['border.hover']}; background: {t['surface.hover']}; }}
QComboBox#zoom {{ border-color: transparent; background: transparent; font-family: "Geist Mono"; font-size: {f['xs']}px; }}
QComboBox#zoom:hover {{ background: {MAUVE_A[3]}; }}
QPushButton#generate {{ border-radius: 8px; padding: 0 16px 0 12px; min-height: 36px; }}

QFrame#sidepanel {{ background: {t['canvas']}; border-right: 1px solid {t['border']}; }}
QFrame#progresscard {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px; }}
QLabel#progresstitle {{ font-size: {f['md']}px; color: {t['fg.default']}; }}
QProgressBar#issueprogress {{ max-height: 6px; min-height: 6px; border-radius: 3px; background: {MAUVE[4]}; }}
QProgressBar#issueprogress::chunk {{ background: {GREEN[9]}; border-radius: 3px; }}
QLabel#progressnote {{ color: {t['fg.muted']}; font-size: {f['xs']}px; }}
QLabel#progressnote[tone="warn"] {{ color: {t['warning']}; }}
QPushButton#nextstep {{ background: transparent; border: none; color: {t['accent.fg']}; padding: 2px 0; min-height: 24px;
                        font-weight: 600; text-align: left; }}
QPushButton#nextstep:hover {{ color: {t['accent.solid.hover']}; text-decoration: underline; }}

/* Start page */
QLabel#display {{ font-size: 30px; font-weight: 600; color: {t['fg.default']}; }}
QLabel#lead {{ font-size: {f['md']}px; color: {t['fg.muted']}; }}
QFrame#hero {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}
QLabel#herotitle {{ font-size: 26px; font-weight: 600; }}
QLabel#kicker {{ color: {t['accent.fg']}; font-size: {f['xs']}px; font-weight: 600; }}
QLabel#meta {{ color: {t['fg.muted']}; }}
QFrame#issuerow {{ background: transparent; border-bottom: 1px solid {t['border']}; }}
QFrame#issuerow:hover {{ background: {t['surface']}; }}
QLabel#rowtitle {{ font-weight: 600; font-size: {f['md']}px; }}
QLabel#statuschip[tone="draft"] {{ background: {t['accent.subtle']}; color: {t['accent.fg']}; border-radius: {r['l2']}px; padding: 2px 8px; font-size: {f['xs']}px; font-weight: 500; }}
QLabel#statuschip[tone="exported"] {{ background: {t['success.bg']}; color: {t['success']}; border-radius: {r['l2']}px; padding: 2px 8px; font-size: {f['xs']}px; font-weight: 500; }}
QLabel#statuschip[tone="historical"] {{ background: {MAUVE_A[3]}; color: {t['fg.muted']}; border-radius: {r['l2']}px; padding: 2px 8px; font-size: {f['xs']}px; font-weight: 500; }}
QPushButton#ghost {{ background: transparent; border: none; color: {t['fg.muted']}; font-weight: 500; padding: 0 10px; }}
QPushButton#ghost:hover {{ color: {t['fg.default']}; background: {MAUVE_A[3]}; }}
QPushButton#rowaction {{ min-height: 30px; padding: 0 12px; border-radius: 6px; }}

/* Workspace frames */
QFrame#toolbar {{ background: {t['surface']}; border-bottom: 1px solid {t['border']}; }}
QFrame#statusrow {{ background: {t['surface']}; border-top: 1px solid {t['border']}; }}
QFrame#vline {{ background: {t['border']}; max-width: 1px; min-width: 1px; margin: 6px 4px; }}
QFrame#tray {{ background: {t['canvas']}; border-left: 1px solid {t['border']}; }}
QFrame#source {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: {r['l3']}px; }}
QFrame#source[feeds="true"] {{ border: 1px solid {t['accent.border']}; background: {PURPLE[2]}; }}
QScrollArea {{ background: transparent; border: none; }}

/* Progress, sliders, scrollbars, splitter */
QProgressBar {{ border: none; background: {MAUVE_A[3]}; max-height: 4px; border-radius: 2px; }}
QProgressBar::chunk {{ background: {t['accent.solid']}; border-radius: 2px; }}
QSlider::groove:horizontal {{ height: 4px; background: {MAUVE[5]}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t['accent.solid']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: #ffffff;
                              border: 1px solid {t['border.hover']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {MAUVE[6]}; border-radius: 4px; min-height: 32px; margin: 2px; }}
QScrollBar::handle:vertical:hover {{ background: {MAUVE[8]}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {MAUVE[6]}; border-radius: 4px; min-width: 32px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}
QDialogButtonBox QPushButton {{ min-width: 80px; }}
"""


def css_variables() -> str:
    """The same tokens for the canvas's editor controls (web page)."""
    names = {
        "--ed-canvas": T["workspace"], "--ed-surface": T["surface"], "--ed-surface-hover": T["surface.hover"],
        "--ed-surface-active": T["surface.active"], "--ed-fg": T["fg.default"], "--ed-fg-muted": T["fg.muted"],
        "--ed-fg-subtle": T["fg.subtle"], "--ed-border": T["border"], "--ed-border-outline": T["border.outline"],
        "--ed-border-hover": T["border.hover"], "--ed-accent": T["accent.solid"],
        "--ed-accent-hover": T["accent.solid.hover"], "--ed-accent-fg": T["accent.fg"],
        "--ed-accent-subtle": T["accent.subtle"], "--ed-accent-subtle-hover": T["accent.subtle.hover"],
        "--ed-accent-border": T["accent.border"], "--ed-accent-a3": PURPLE_A[3], "--ed-accent-a6": PURPLE_A[6],
        "--ed-gray-a3": MAUVE_A[3], "--ed-gray-a4": MAUVE_A[4],
        "--ed-success": T["success"], "--ed-warning": T["warning"], "--ed-warning-bg": T["warning.bg"],
        "--ed-warning-border": T["warning.border"], "--ed-error": T["error"], "--ed-error-bg": T["error.bg"],
        "--ed-tooltip": T["tooltip"],
        "--ed-shadow-sm": f"0 2px 4px {MAUVE_A[4]}, 0 0 1px {MAUVE_A[4]}",
        "--ed-shadow-md": f"0 4px 8px {MAUVE_A[4]}, 0 0 1px {MAUVE_A[4]}",
        "--ed-shadow-lg": f"0 8px 16px {MAUVE_A[4]}, 0 0 1px {MAUVE_A[4]}",
        "--ed-r1": f"{RADII['l1']}px", "--ed-r2": f"{RADII['l2']}px", "--ed-r3": f"{RADII['l3']}px",
    }
    return ":root{" + "".join(f"{k}:{v};" for k, v in names.items()) + "}"

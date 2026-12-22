"""Newsletter Studio design system: tokens and the application stylesheet.

Art direction: an editorial publishing studio. Warm paper-toned neutrals, deep
ink text, one restrained purple accent (kin to the Koinonia #7030A0), an
editorial serif for headings (Newsreader) over a neutral sans for the interface
(Inter), hairlines instead of boxes, and depth only where something sits on
top of something else (pages on the desk, covers on the shelf, popovers).

The component vocabulary (button variants, inputs, menus, focus) was first
modelled on Park UI; the values here are the product's own.

The printed newsletter is never styled from here; its design and colours come
from the Koinonia template and the issue palette.
"""
from __future__ import annotations

# ------------------------------------------------------------------ colour
PAPER = {
    "paper": "#f6f4ef",       # application background
    "paper.deep": "#efebe4",  # navigation panels
    "desk": "#e8e4dc",        # the desk the A4 pages lie on
    "sheet": "#fffefb",       # raised surfaces: inputs, popovers, panels
    "hairline": "#e3ded4",
    "hairline.strong": "#d3cdc1",
    "hairline.hover": "#bfb8aa",
}
INK = {"ink": "#1d1a23", "ink.2": "#57525d", "ink.3": "#8a8590", "ink.4": "#b3aeb6"}
ACCENT = {"accent": "#6b3fa0", "accent.hover": "#5b3489", "accent.ink": "#5a3389",
          "accent.tint": "#f1ebf7", "accent.tint.2": "#e8dff2", "accent.line": "#c9b4e2"}
STATUS = {"success": "#2f7a52", "success.bg": "#e6f1e9", "success.dot": "#3a9466",
          "warning": "#94570a", "warning.bg": "#faf0dc", "warning.border": "#ead3a3", "warning.dot": "#d29a2a",
          "error": "#b23a33", "error.bg": "#fae9e6", "error.dot": "#cf4d45",
          "excluded.dot": "#aaa49b"}

T = {
    # semantic names used across the interface
    "canvas": PAPER["paper"], "panel": PAPER["paper.deep"], "workspace": PAPER["desk"],
    "surface": PAPER["sheet"], "surface.hover": "#faf8f3", "surface.active": "#f2efe8",
    "fg.default": INK["ink"], "fg.muted": INK["ink.2"], "fg.subtle": INK["ink.3"], "fg.faint": INK["ink.4"],
    "border": PAPER["hairline"], "border.outline": PAPER["hairline.strong"], "border.hover": PAPER["hairline.hover"],
    "accent.solid": ACCENT["accent"], "accent.solid.hover": ACCENT["accent.hover"], "accent.fg": ACCENT["accent.ink"],
    "accent.subtle": ACCENT["accent.tint"], "accent.subtle.hover": ACCENT["accent.tint.2"],
    "accent.subtle.active": ACCENT["accent.tint.2"], "accent.border": ACCENT["accent.line"],
    "accent.text": ACCENT["accent.ink"],
    "tooltip": INK["ink"],
    **STATUS,
}
SELECTION_BG = "rgba(107, 63, 160, 0.16)"
RADII = {"l1": 3, "l2": 6, "l3": 10}
FONT_PX = {"xs": 12, "sm": 14, "md": 15, "lg": 18, "xl": 22, "2xl": 26, "display": 32}

# Typefaces. Each bundled static weight carries its own family name (Inter's typographic
# family names were removed when it was bundled), so "Inter Medium" means the same font on
# macOS, Windows and Linux; asking for a weight of one family is resolved differently per platform.
SANS, SANS_MEDIUM, SANS_SEMI, SANS_BOLD = "Inter", "Inter Medium", "Inter SemiBold", "Inter"
SERIF, SERIF_MEDIUM, SERIF_SEMI = "Newsreader", "Newsreader Medium", "Newsreader SemiBold"
MONO = SANS  # paths and page numbers: Inter's own figures are clear and even; no second typeface
UI_FAMILIES = (SANS, SANS_MEDIUM, SANS_SEMI, SERIF, SERIF_MEDIUM, SERIF_SEMI)

# Status glyphs keep meaning without colour (shape + restrained colour).
STATUS_COLOUR = {"ready": T["success.dot"], "missing": T["error.dot"], "partial": T["warning.dot"],
                 "review": T["warning.dot"], "excluded": T["excluded.dot"]}

# ------------------------------------------------------------------ motion
# Fast, deliberate, decelerating. No bounce, no idle movement. Every animation
# collapses to an instant state change when reduced motion is on.
MOTION = {
    "instant": 0,
    "fast": 120,       # hover, press, small state changes
    "base": 180,       # reveal of contextual controls, selection movement
    "slow": 260,       # panels, page/content transitions
    "emphasis": 320,   # opening a publication
    "stagger": 24,     # between items revealed together (max 6 items)
    "ease": "OutCubic",        # Qt QEasingCurve name for entering / moving
    "ease.exit": "InCubic",    # leaving
    "css.ease": "cubic-bezier(0.2, 0.8, 0.2, 1)",
    "css.exit": "cubic-bezier(0.4, 0, 1, 1)",
    "lift": 6,          # px a cover rises on hover
    "press": 1,         # px a button sinks when pressed
}


def qss() -> str:
    """The whole application stylesheet."""
    t, r, f = T, RADII, FONT_PX
    from .icons import icon_path
    down, up = icon_path("chevron-down"), icon_path("chevron-up")
    caret = icon_path("caret-down", t["fg.muted"])
    return f"""
* {{ font-family: "{SANS}", "Segoe UI", system-ui, sans-serif; font-size: {f['sm']}px; color: {t['fg.default']}; }}
QMainWindow, QDialog, QWidget#start, QWidget#library, QWidget#workspace, QWidget#settingspage {{ background: {t['canvas']}; }}
QToolTip {{ background: {t['tooltip']}; color: #fbfaf7; border: none; border-radius: {r['l1'] + 1}px;
            padding: 5px 8px; font-size: {f['xs']}px; }}

/* Type */
QLabel#display, QLabel#pubtitle {{ font-family: "{SERIF_MEDIUM}"; font-size: 28px; color: {t['fg.default']}; }}
QLabel#h1, QLabel#title, QLabel#pagetitle {{ font-family: "{SERIF_MEDIUM}"; font-size: {f['2xl']}px; color: {t['fg.default']}; }}
QLabel#h2, QLabel#sectiontitle {{ font-family: "{SERIF_MEDIUM}"; font-size: {f['lg']}px; color: {t['fg.default']}; margin-top: 4px; }}
QLabel#featuretitle {{ font-family: "{SERIF_MEDIUM}"; font-size: {f['display']}px; color: {t['fg.default']}; }}
QLabel#lead, QLabel#pubsub, QLabel#pageintro {{ color: {t['fg.muted']}; font-size: {f['sm']}px; }}
QLabel#muted, QLabel#sub, QLabel#foot, QLabel#meta {{ color: {t['fg.muted']}; }}
QLabel#faint {{ color: {t['fg.subtle']}; font-size: {f['xs']}px; }}
QLabel#serifnote {{ font-family: "{SERIF}"; font-style: italic; color: {t['fg.muted']}; font-size: {f['md']}px; }}
QLabel#fieldlabel {{ font-family: "{SANS_MEDIUM}"; color: {t['fg.muted']}; font-size: 13px; }}
QLabel#mono {{ font-family: "{MONO}"; font-size: {f['xs']}px; color: {t['fg.muted']}; }}
QLabel#chip {{ font-size: {f['sm']}px; color: {t['fg.subtle']}; }}
QLabel#ok {{ color: {t['success']}; }}
QLabel#warn {{ color: {t['warning']}; }}
QLabel#error {{ color: {t['error']}; }}
QLabel#status {{ color: {t['fg.subtle']}; font-size: {f['xs']}px; }}
QLabel#saved {{ color: {t['fg.subtle']}; font-size: {f['xs']}px; }}

/* Buttons: primary (filled), default (outlined), quiet (text), icon */
QPushButton {{ background: {t['surface']}; color: {t['fg.default']}; border: 1px solid {t['border.outline']};
               border-radius: {r['l2']}px; padding: 0 14px; min-height: 32px; font-family: "{SANS_MEDIUM}"; }}
QPushButton:hover {{ background: {t['surface.hover']}; border-color: {t['border.hover']}; }}
QPushButton:pressed {{ background: {t['surface.active']}; padding-top: 1px; }}
QPushButton:focus {{ border-color: {t['accent.solid']}; }}
QPushButton:disabled {{ color: {t['fg.faint']}; background: {t['canvas']}; border-color: {t['border']}; }}
QPushButton#primary, QPushButton#generate {{ background: {t['accent.solid']}; color: #fdfcfa;
    border: 1px solid {t['accent.solid']}; font-family: "{SANS_SEMI}"; }}
QPushButton#primary:hover, QPushButton#generate:hover {{ background: {t['accent.solid.hover']}; border-color: {t['accent.solid.hover']}; }}
QPushButton#primary:disabled, QPushButton#generate:disabled {{ background: {t['accent.border']}; border-color: {t['accent.border']}; color: #fdfcfa; }}
QPushButton#quiet, QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {t['fg.muted']}; padding: 0 10px; }}
QPushButton#quiet:hover, QPushButton#ghost:hover {{ background: rgba(29,26,35,0.05); color: {t['fg.default']}; }}
QPushButton#danger {{ background: transparent; border: 1px solid transparent; color: {t['error']}; padding: 0 10px; }}
QPushButton#danger:hover {{ background: {t['error.bg']}; }}
QPushButton#plain {{ background: {t['surface']}; }}
QPushButton#rowaction {{ min-height: 28px; padding: 0 12px; }}
QPushButton#nextstep {{ background: transparent; border: none; color: {t['accent.fg']}; padding: 0; min-height: 22px;
                        font-family: "{SANS_MEDIUM}"; text-align: left; }}
QPushButton#nextstep:hover {{ color: {t['accent.solid.hover']}; text-decoration: underline; }}

QToolButton {{ background: transparent; border: none; border-radius: {r['l2']}px; padding: 6px 8px; color: {t['fg.default']}; }}
QToolButton:hover {{ background: rgba(29,26,35,0.05); }}
QToolButton:pressed {{ background: rgba(29,26,35,0.08); }}
QToolButton:checked {{ background: {t['accent.subtle']}; color: {t['accent.fg']}; }}
QToolButton:disabled {{ color: {t['fg.faint']}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QToolButton#iconbutton {{ padding: 6px; color: {t['fg.muted']}; }}
QToolButton#filter {{ color: {t['fg.muted']}; padding: 6px 10px; border-radius: {r['l2']}px; }}
QToolButton#filter:hover {{ color: {t['fg.default']}; }}
QToolButton#filter:checked {{ background: {t['surface']}; color: {t['fg.default']}; border: 1px solid {t['border']}; }}
QToolButton#segment {{ padding: 5px 7px; border-radius: {r['l2']}px; }}
QToolButton#segment:checked {{ background: {t['surface']}; border: 1px solid {t['border']}; }}

/* Inputs */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox, QDateEdit {{
    background: {t['surface']}; border: 1px solid {t['border.outline']}; border-radius: {r['l2']}px;
    padding: 6px 10px; min-height: 20px; selection-background-color: {t['accent.subtle.hover']};
    selection-color: {t['fg.default']}; }}
QLineEdit:hover, QPlainTextEdit:hover, QSpinBox:hover, QComboBox:hover {{ border-color: {t['border.hover']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {t['accent.solid']}; }}
QLineEdit:disabled, QComboBox:disabled {{ background: {t['canvas']}; color: {t['fg.subtle']}; }}
QLineEdit#search {{ border-radius: 16px; padding: 5px 12px 5px 6px; background: {t['surface']}; }}
QComboBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url("{down}"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border.outline']}; border-radius: {r['l2']}px;
                               padding: 4px; outline: 0; selection-background-color: {t['accent.subtle']};
                               selection-color: {t['fg.default']}; }}
QSpinBox {{ padding-left: 10px; padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 20px; subcontrol-origin: border; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-arrow {{ image: url("{up}"); width: 12px; height: 12px; }}
QSpinBox::down-arrow {{ image: url("{down}"); width: 12px; height: 12px; }}
QCheckBox, QRadioButton {{ spacing: 10px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {t['border.hover']}; background: {t['surface']}; }}
QCheckBox::indicator {{ border-radius: {r['l1']}px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {t['accent.solid']}; border-color: {t['accent.solid']}; }}

/* Menus */
QMenu {{ background: {t['surface']}; border: 1px solid {t['border.outline']}; border-radius: {r['l2'] + 2}px; padding: 5px; }}
QMenu::item {{ padding: 7px 14px 7px 10px; border-radius: {r['l1'] + 1}px; color: {t['fg.default']}; }}
QMenu::item:selected {{ background: {t['accent.subtle']}; color: {t['fg.default']}; }}
QMenu::item:disabled {{ color: {t['fg.subtle']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 4px; }}
QMenu::icon {{ padding-left: 8px; }}

/* Tabs (still used by a few dialogs) */
QTabWidget::pane {{ border: none; border-top: 1px solid {t['border']}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t['fg.muted']}; padding: 9px 14px; border: none;
                border-bottom: 2px solid transparent; margin-right: 4px; }}
QTabBar::tab:hover {{ color: {t['fg.default']}; }}
QTabBar::tab:selected {{ color: {t['fg.default']}; border-bottom: 2px solid {t['accent.solid']}; }}

QGroupBox {{ background: transparent; border: none; border-top: 1px solid {t['border']}; margin-top: 26px; padding: 18px 0 8px;
             font-family: "{SERIF_MEDIUM}"; font-size: {f['md']}px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 0; top: 2px; padding: 0; color: {t['fg.default']}; }}

/* Lists and tables */
QTableWidget, QTableView, QListWidget, QTreeWidget {{ background: transparent; border: none; outline: 0;
    selection-background-color: {t['accent.subtle']}; selection-color: {t['fg.default']}; gridline-color: {t['border']}; }}
QTableWidget::item, QTableView::item {{ padding: 6px 8px; border-bottom: 1px solid {t['border']}; }}
QHeaderView::section {{ background: transparent; color: {t['fg.subtle']}; font-size: {f['xs']}px; border: none;
                        border-bottom: 1px solid {t['border']}; padding: 8px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QListWidget::item {{ border-radius: {r['l2']}px; }}
QListWidget#settingsnav {{ background: transparent; border: none; padding: 0; }}
QListWidget#settingsnav::item {{ padding: 5px 12px; margin: 1px 0; color: {t['fg.muted']}; border-radius: {r['l2']}px; }}
QListWidget#settingsnav::item:hover {{ color: {t['fg.default']}; background: rgba(29,26,35,0.04); }}
QListWidget#settingsnav::item:selected {{ background: {t['surface']}; color: {t['fg.default']}; border: 1px solid {t['border']}; }}
QListWidget#records {{ background: transparent; border: none; }}
QListWidget#records::item {{ border-radius: {r['l2']}px; margin: 0; padding: 0; }}
QListWidget#records::item:hover {{ background: rgba(29,26,35,0.035); }}
QListWidget#records::item:selected {{ background: {t['surface']}; border: 1px solid {t['border']}; }}

/* Workspace chrome */
QFrame#toolbar {{ background: {t['canvas']}; border-bottom: 1px solid {t['border']}; }}
QToolButton#brandmark {{ background: {t['fg.default']}; color: {t['canvas']}; border-radius: 7px; padding: 0;
    font-family: "{SERIF_SEMI}"; font-size: 17px; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; }}
QToolButton#brandmark:hover {{ background: {t['accent.solid']}; }}
QToolButton#crumb {{ color: {t['fg.subtle']}; padding: 5px 6px; }}
QToolButton#crumb:hover {{ color: {t['fg.default']}; }}
QLabel#crumbsep {{ color: {t['fg.faint']}; padding: 0 1px; }}
QToolButton#crumbcurrent {{ font-family: "{SERIF_MEDIUM}"; font-size: 17px; padding: 4px 22px 4px 6px; }}
QToolButton#crumbcurrent::menu-indicator {{ image: url("{caret}"); subcontrol-origin: padding;
    subcontrol-position: right center; width: 10px; height: 10px; right: 6px; }}
QToolButton#chipbutton {{ border: 1px solid {t['border']}; border-radius: {r['l2']}px; padding: 5px 9px; background: transparent; color: {t['fg.muted']}; }}
QToolButton#chipbutton:hover {{ border-color: {t['border.hover']}; color: {t['fg.default']}; }}
QComboBox#zoom {{ border-color: transparent; background: transparent; font-size: {f['sm']}px;
                  padding: 4px 22px 4px 6px; min-height: 18px; }}
QComboBox#zoom:hover {{ background: rgba(29,26,35,0.05); }}
QPushButton#generate {{ padding: 0 14px 0 11px; min-height: 32px; }}
QFrame#vline {{ background: {t['border']}; max-width: 1px; min-width: 1px; margin: 7px 6px; }}
QFrame#statusrow {{ background: {t['canvas']}; border-top: 1px solid {t['border']}; }}

QFrame#sidepanel {{ background: {t['panel']}; border-right: 1px solid {t['border']}; }}
QFrame#progresshead {{ background: transparent; border-bottom: 1px solid {t['border']}; }}
QLabel#progresstitle {{ font-size: 13px; color: {t['fg.muted']}; }}
QProgressBar#issueprogress {{ max-height: 3px; min-height: 3px; border-radius: 1px; background: {t['border']}; border: none; }}
QProgressBar#issueprogress::chunk {{ background: {t['success.dot']}; border-radius: 1px; }}
QLabel#progressnote {{ color: {t['fg.subtle']}; font-size: {f['xs']}px; }}
QLabel#progressnote[tone="warn"] {{ color: {t['warning']}; }}
QTreeWidget#sections {{ background: transparent; border: none; padding: 0; }}
QTreeWidget#sections::item {{ border: none; padding: 0; }}
QTreeWidget#sections::branch {{ background: transparent; image: none; }}
QFrame#tray {{ background: {t['panel']}; border-left: 1px solid {t['border']}; }}
QFrame#source {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: {r['l2'] + 2}px; }}
QFrame#source[feeds="true"] {{ border: 1px solid {t['accent.border']}; }}
QScrollArea {{ background: transparent; border: none; }}

/* Library */
QFrame#libraryhead {{ background: transparent; border-bottom: 1px solid {t['border']}; }}
QFrame#feature {{ background: transparent; border-bottom: 1px solid {t['border']}; }}
QFrame#issuerow {{ background: transparent; border-bottom: 1px solid {t['border']}; }}
QFrame#issuerow:hover {{ background: rgba(255,254,251,0.7); }}
QLabel#rowtitle {{ font-family: "{SERIF_MEDIUM}"; font-size: 17px; }}
QLabel#statuschip {{ font-size: {f['xs']}px; padding: 2px 0; color: {t['fg.muted']}; }}
QLabel#empty {{ font-family: "{SERIF}"; font-style: italic; color: {t['fg.subtle']}; font-size: {f['lg']}px; }}

/* Settings */
QFrame#settingsside {{ background: {t['panel']}; border-right: 1px solid {t['border']}; }}
QLabel#navgroup {{ font-family: "{SERIF}"; font-style: italic; color: {t['fg.subtle']}; font-size: {f['md']}px; padding: 0 0 6px 1px; }}
QFrame#savebar {{ background: {t['canvas']}; border-top: 1px solid {t['border']}; }}
QFrame#recordpanel {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: {r['l3']}px; }}
QLabel#monogram {{ background: {t['accent.subtle']}; color: {t['accent.fg']}; border-radius: 8px;
                   font-family: "{SERIF_MEDIUM}"; font-size: 15px; }}
QLabel#recordtitle {{ font-family: "{SANS_MEDIUM}"; font-size: {f['sm']}px; }}
QLabel#recordsub {{ color: {t['fg.muted']}; font-size: 13px; }}
QLabel#recordnote {{ color: {t['fg.subtle']}; font-size: {f['xs']}px; }}
QLabel#recordnote[tone="warn"] {{ color: {t['warning']}; }}
QFrame#reviewline {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: {r['l2'] + 2}px; }}
QFrame#reviewline[tone="due"] {{ background: {t['warning.bg']}; border-color: {t['warning.border']}; }}
QFrame#handover {{ background: {t['accent.subtle']}; border: 1px solid {t['accent.border']}; border-radius: {r['l3']}px; }}
QFrame#handover[tone="urgent"] {{ background: {t['warning.bg']}; border-color: {t['warning.border']}; }}
QFrame#handovertile {{ background: {t['surface']}; border: 1px solid {t['accent.border']}; border-radius: {r['l2'] + 2}px; }}

/* Progress, sliders, scrollbars, splitter */
QProgressBar {{ border: none; background: {t['border']}; max-height: 3px; border-radius: 1px; }}
QProgressBar::chunk {{ background: {t['accent.solid']}; border-radius: 1px; }}
QSlider::groove:horizontal {{ height: 3px; background: {t['border.outline']}; border-radius: 1px; }}
QSlider::sub-page:horizontal {{ background: {t['accent.solid']}; border-radius: 1px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: {t['surface']};
                              border: 1px solid {t['border.hover']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: rgba(29,26,35,0.16); border-radius: 3px; min-height: 32px; margin: 2px 3px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(29,26,35,0.30); }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: rgba(29,26,35,0.16); border-radius: 3px; min-width: 32px; margin: 3px 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}
QDialogButtonBox QPushButton {{ min-width: 84px; }}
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
        "--ed-accent-border": T["accent.border"], "--ed-accent-a3": "rgba(107,63,160,0.06)",
        "--ed-accent-a6": "rgba(107,63,160,0.22)", "--ed-selection": SELECTION_BG,
        "--ed-gray-a3": "rgba(29,26,35,0.05)", "--ed-gray-a4": "rgba(29,26,35,0.08)",
        "--ed-success": T["success"], "--ed-success-bg": T["success.bg"], "--ed-warning": T["warning"],
        "--ed-warning-bg": T["warning.bg"], "--ed-warning-border": T["warning.border"], "--ed-error": T["error"],
        "--ed-error-bg": T["error.bg"], "--ed-tooltip": T["tooltip"],
        "--ed-shadow-sm": "0 1px 2px rgba(41,33,20,0.08), 0 0 0 1px rgba(41,33,20,0.04)",
        "--ed-shadow-md": "0 2px 6px rgba(41,33,20,0.08), 0 0 0 1px rgba(41,33,20,0.05)",
        "--ed-shadow-lg": "0 10px 28px rgba(41,33,20,0.14), 0 0 0 1px rgba(41,33,20,0.06)",
        "--ed-page-shadow": "0 1px 1px rgba(41,33,20,0.06), 0 3px 8px rgba(41,33,20,0.07), 0 14px 32px rgba(41,33,20,0.07)",
        "--ed-r1": f"{RADII['l1']}px", "--ed-r2": f"{RADII['l2']}px", "--ed-r3": f"{RADII['l3']}px",
        "--ed-ease": MOTION["css.ease"], "--ed-exit": MOTION["css.exit"],
        "--ed-fast": f"{MOTION['fast']}ms", "--ed-base": f"{MOTION['base']}ms", "--ed-slow": f"{MOTION['slow']}ms",
    }
    return ":root{" + "".join(f"{k}:{v};" for k, v in names.items()) + "}"

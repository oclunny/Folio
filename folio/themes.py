"""Application-wide palettes and widget styling."""
from PySide6.QtGui import QColor, QPalette

# Background, sidebar, surface, border, text, muted text, accent, and text on accent.
THEMES = {
    'Gruvbox': {
        'Dark': ('#282828', '#32302f', '#3c3836', '#504945', '#ebdbb2', '#bdae93', '#d8a657', '#282828'),
        'Light': ('#fbf1c7', '#f2e5bc', '#fff7d6', '#d5c4a1', '#3c3836', '#665c54', '#9d5800', '#ffffff'),
    },
    'Midnight': {
        'Dark': ('#191d28', '#202534', '#262c3d', '#3a435b', '#e1e7f5', '#a6b2cb', '#a5b4fc', '#191d28'),
        'Light': ('#f0f2fb', '#e5e9f7', '#fafbff', '#c5cce2', '#242a40', '#505b75', '#4857a5', '#ffffff'),
    },
    'Paper': {
        'Dark': ('#252824', '#2d312b', '#343a32', '#465045', '#eceee5', '#bdc7b7', '#a8c3ad', '#212820'),
        'Light': ('#f6f5f1', '#eeede8', '#ffffff', '#d5d4ce', '#292d30', '#60666b', '#356859', '#ffffff'),
    },
    'Nord': {
        'Dark': ('#2e3440', '#272d38', '#3b4252', '#4c566a', '#eceff4', '#c2ccd9', '#88c0d0', '#202631'),
        'Light': ('#eceff4', '#e5e9f0', '#f7f9fc', '#c6cfdd', '#2e3440', '#4c566a', '#36566f', '#ffffff'),
    },
    'Catppuccin': {
        # Mocha and Latte, respectively.
        'Dark': ('#1e1e2e', '#181825', '#313244', '#45475a', '#cdd6f4', '#a6adc8', '#cba6f7', '#1e1e2e'),
        'Light': ('#eff1f5', '#e6e9ef', '#f9faff', '#bcc0cc', '#4c4f69', '#5c5f77', '#7432c5', '#ffffff'),
    },
    'Solarized': {
        'Dark': ('#002b36', '#00242d', '#073642', '#345662', '#eee8d5', '#a7b6b3', '#65c5b9', '#002b36'),
        'Light': ('#fdf6e3', '#eee8d5', '#fffaf0', '#d5cdb6', '#354d56', '#52636a', '#186b66', '#ffffff'),
    },
    'Tokyo Night': {
        'Dark': ('#1a1b26', '#16161e', '#24283b', '#414868', '#c0caf5', '#a9b1d6', '#8aacfa', '#1a1b26'),
        'Light': ('#e9e9ed', '#dddee7', '#f5f5f8', '#bbc0cf', '#343b58', '#505a77', '#34548a', '#ffffff'),
    },
    'Ember': {
        'Dark': ('#241a18', '#2d201c', '#382822', '#604237', '#ffece0', '#d4ae9c', '#ff9a62', '#2d180f'),
        'Light': ('#fff3e8', '#f6e2d2', '#fffbf7', '#dbc0ae', '#3e291f', '#755448', '#a63c12', '#ffffff'),
    },
}
CONTROL_RADIUS = 12
ROW_RADIUS = 8
POPUP_RADIUS = 12

DEFAULT_THEME = 'Gruvbox Dark'
LEGACY_THEMES = {'Midnight': 'Midnight Dark', 'Paper': 'Paper Light'}


def apply_theme(app, name):
    if not isinstance(name, str):
        name = DEFAULT_THEME
    name = LEGACY_THEMES.get(name, name)
    family, _, variant = name.rpartition(' ')
    if variant not in THEMES.get(family, {}):
        name = DEFAULT_THEME
        family, variant = name.rsplit(' ', 1)
    bg, side, surface, border, text, muted, accent, on_accent = THEMES[family][variant]
    palette = QPalette()
    for role, color in {
        QPalette.Window: bg, QPalette.WindowText: text, QPalette.Base: surface,
        QPalette.AlternateBase: side, QPalette.Text: text, QPalette.Button: side,
        QPalette.ButtonText: text, QPalette.Highlight: accent,
        QPalette.HighlightedText: on_accent, QPalette.Link: accent,
        QPalette.ToolTipBase: surface, QPalette.ToolTipText: text,
        QPalette.PlaceholderText: muted, QPalette.Mid: border,
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f'''
        QWidget {{ background: {bg}; color: {text}; font-family: "Inter", "Noto Sans", sans-serif; font-size: 14px; }}
        QWidget#sidebar {{ background: {side}; border-right: 1px solid {border}; }}
        QWidget#sidebar QLabel {{ background: transparent; }}
        QLabel#brand {{ color: {accent}; font-size: 34px; font-weight: 700; padding: 6px 0; }}
        QLabel#title {{ font-size: 25px; font-weight: 600; padding: 6px 0 14px; }}
        QLabel#sectionTitle {{ font-size: 21px; font-weight: 600; }}
        QLabel#hero {{ font-size: 30px; font-weight: 600; }}
        QLabel#welcomeText {{ color: {muted}; font-size: 15px; padding-bottom: 10px; }}
        QLabel#welcomeTipCaption, QLabel#activeVaultCaption {{ color: {accent}; font-size: 11px; font-weight: 700; }}
        QLabel#welcomeTip {{ color: {muted}; }}
        QWidget#activeVault {{ background: {surface}; border: 1px solid {border}; border-radius: 9px; }}
        QLabel#activeVaultName {{ font-size: 15px; font-weight: 600; }}
        QLabel#profileName {{ font-weight: 600; }}
        QWidget#profileCard {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
        QWidget#profileCard QLabel {{ background: transparent; border: none; }}
        QFrame#imagePanel, QFrame#videoPanel {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
        QFrame#imagePanel QWidget, QFrame#videoPanel QLabel, QWidget#videoCanvas {{ background: transparent; }}
        QSlider#videoSeek {{ background: transparent; min-height: 26px; }}
        QSlider#videoSeek::groove:horizontal {{ background: {border}; height: 6px; border-radius: 3px; }}
        QSlider#videoSeek::sub-page:horizontal {{ background: {accent}; border-radius: 3px; }}
        QSlider#videoSeek::handle:horizontal {{ background: {accent}; width: 14px; margin: -4px 0; border-radius: 7px; }}
        QKeySequenceEdit {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; padding: 6px; }}
        QKeySequenceEdit QLineEdit {{ background: transparent; border: none; padding: 0; margin: 0; }}
        QPushButton#keyReset {{ background: transparent; border: none; padding: 0; font-size: 19px; }}
        QLabel#keybindError {{ color: {accent}; font-size: 12px; }}
        QDialog {{ background: {bg}; }}
        QCheckBox {{ spacing: 10px; padding: 8px 0; }}
        QSpinBox {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; padding: 8px; }}
        QLabel#muted, QStatusBar {{ color: {muted}; font-size: 12px; }}
        QToolBar {{ background: {side}; padding: 3px 12px; spacing: 6px; border: none; border-bottom: 1px solid {border}; }}
        QToolButton, QPushButton {{ background: {side}; border: 1px solid transparent; border-radius: {CONTROL_RADIUS}px; padding: 8px 12px; }}
        QToolBar QToolButton {{ padding: 5px 10px; margin: 0; font-size: 13px; }}
        QPushButton#profileSettings {{ padding: 0; background: transparent; border: 1px solid {border}; border-radius: {CONTROL_RADIUS}px; }}
        QPushButton#stepButton, QPushButton#stepButton:hover, QPushButton#stepButton:pressed {{ padding: 0; background: transparent; border: none; font-size: 20px; color: {text}; }}
        QPushButton#stepButton:hover {{ color: {accent}; }}
        QToolButton:hover, QPushButton:hover {{ background: {surface}; border-color: {border}; }}
        QPushButton#vaultAction, QPushButton#closeFile {{ background: transparent; border: none; padding: 0; font-size: 21px; }}
        QPushButton#vaultAction:hover, QPushButton#closeFile:hover {{ background: {surface}; color: {accent}; }}
        QPushButton#vaultAction::menu-indicator {{ image: none; width: 0; }}
        QPushButton#organizeButton {{ padding: 8px 6px; }}
        QPushButton#quickSwitcherButton {{ background: {accent}; color: {on_accent}; outline: none; padding: 8px 12px; font-weight: 600; }}
        QPushButton#quickSwitcherButton:hover, QPushButton#quickSwitcherButton:focus {{ border-color: {on_accent}; }}
        QPushButton#welcomeAction {{ background: {surface}; border-color: {border}; outline: none; padding: 11px 14px; font-weight: 600; }}
        QPushButton#welcomeAction:hover, QPushButton#welcomeAction:focus {{ color: {accent}; border-color: {accent}; }}
        QPushButton#primary {{ background: {accent}; color: {on_accent}; padding: 12px 22px; font-weight: 600; }}
        QLineEdit, QComboBox {{ background: {surface}; border: 1px solid {border}; border-radius: {CONTROL_RADIUS}px; padding: 9px; selection-background-color: {accent}; selection-color: {on_accent}; }}
        QLineEdit:focus, QComboBox:focus {{ border-color: {accent}; }}
        QComboBox#optionCombo {{ combobox-popup: 0; }}
        QListWidget {{ background: transparent; border: none; outline: none; padding: 4px 0; }}
        QListWidget::item {{ padding: 10px 12px; margin: 2px 0; border-radius: {ROW_RADIUS}px; }}
        QListWidget::item:hover {{ background: {surface}; }}
        QListWidget::item:selected {{ background: {accent}; color: {on_accent}; }}
        QTreeWidget {{ background: {side}; border: none; outline: none; padding: 2px; }}
        QTreeWidget::item {{ border: none; padding: 0; background: transparent; }}
        QTreeWidget::item:selected, QTreeWidget::item:hover {{ background: transparent; }}
        QTreeWidget::branch, QTreeWidget::branch:selected {{ background: {side}; }}
        QTreeView#pickerFiles {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; padding: 6px; outline: none; }}
        QTreeView#pickerFiles::item {{ padding: 5px 6px; border: none; border-radius: {ROW_RADIUS}px; }}
        QDialog#filePicker QListWidget::item {{ padding: 7px 8px; margin: 1px 0; }}
        QDialog#filePicker QLineEdit, QDialog#filePicker QComboBox {{ padding: 6px 8px; }}
        QDialog#filePicker QPushButton#primary {{ padding: 8px 16px; }}
        QTreeView#pickerFiles::item:selected {{ background: {accent}; color: {on_accent}; }}
        QHeaderView::section {{ background: {surface}; color: {muted}; border: none; border-bottom: 1px solid {border}; padding: 8px; }}
        QPushButton#pickerNavigation {{ background: transparent; border: none; padding: 0; font-size: 20px; }}
        QMenu {{ background: {surface}; border: 1px solid {border}; border-radius: {POPUP_RADIUS}px; padding: 6px; }}
        QMenu::item {{ padding: 8px 16px; border-radius: {ROW_RADIUS}px; }}
        QMenu::item:selected {{ background: {side}; }}
        QMenu#recentMenu::icon {{ position: relative; left: 8px; }}
        QPlainTextEdit, QTextBrowser {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; padding: 24px; selection-background-color: {accent}; selection-color: {on_accent}; }}
        QPlainTextEdit {{ font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 15px; }}
        QTabBar#fileTabs {{ outline: none; }}
        QTabBar#fileTabs::tab {{ background: {side}; color: {muted}; border: 1px solid transparent; border-radius: {ROW_RADIUS}px; padding: 7px 12px; margin-right: 4px; }}
        QTabBar#fileTabs::tab:selected {{ background: {surface}; color: {text}; }}
        QTabBar#fileTabs::tab:selected:focus {{ border-color: {accent}; }}
        QTabBar#fileTabs::tab:hover {{ color: {accent}; }}
        QTabBar#fileTabs::tear {{ image: none; width: 0; }}
        QScrollArea#tabViewport {{ background: {bg}; border: none; }}
        QPushButton#tabScrollArrow {{ background: {bg}; padding: 0; border: none; border-radius: {ROW_RADIUS}px; font-size: 20px; }}
        QPushButton#tabScrollArrow:hover {{ background: {surface}; color: {accent}; }}
        QPushButton#tabScrollArrow:disabled {{ color: {border}; }}
        QPushButton#markdownTool {{ background: {side}; border: 1px solid transparent; border-radius: {CONTROL_RADIUS}px; padding: 0; }}
        QPushButton#markdownTool:hover, QPushButton#markdownTool:focus {{ background: {surface}; border-color: {border}; }}
        QPushButton#markdownTool:pressed {{ border-color: {accent}; }}
        QWidget#tabCloseSlot {{ background: transparent; }}
        QPushButton#tabClose {{ background: transparent; border: none; padding: 0; color: {muted}; }}
        QPushButton#tabClose:hover {{ background: {border}; color: {text}; border-radius: {ROW_RADIUS}px; }}
        QSplitter::handle {{ background: {bg}; width: 10px; }}
        QSplitter#noteSplit::handle:horizontal {{ width: 20px; background: {bg}; }}
        QStatusBar {{ border-top: 1px solid {border}; padding: 4px 12px; }}
        QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px 1px; border: none; }}
        QWidget#qt_scrollarea_vcontainer, QWidget#qt_scrollarea_hcontainer {{ background: transparent; border: none; }}
        QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 1px 2px; border: none; }}
        QScrollBar::handle:vertical {{ background: transparent; border-radius: 3px; min-height: 32px; }}
        QScrollBar::handle:horizontal {{ background: transparent; border-radius: 3px; min-width: 32px; }}
        QAbstractScrollArea:hover QScrollBar::handle:vertical, QAbstractScrollArea:hover QScrollBar::handle:horizontal {{ background: {border}; }}
        QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: {muted}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; width: 0px; border: none; background: transparent; }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ height: 0px; width: 0px; border: none; background: transparent; }}
        QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical, QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal {{ width: 0; height: 0; background: transparent; border: none; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical, QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; border: none; }}
        QAbstractScrollArea::corner {{ background: transparent; border: none; }}
        QListView#optionList {{ background: transparent; border: none; outline: none; padding: 11px 5px; }}
        QListView#optionList QWidget#qt_scrollarea_viewport {{ background: transparent; }}
        QListView#optionList::item {{ background: transparent; padding: 7px 9px; margin: 2px 0; border-radius: {ROW_RADIUS}px; }}
        QListView#optionList::item:hover {{ background: {side}; }}
        QListView#optionList::item:selected {{ background: {accent}; color: {on_accent}; }}
    ''')
    return name

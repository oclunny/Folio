"""Application-wide palettes and widget styling."""
from PySide6.QtGui import QColor, QPalette

THEMES = {
    'Gruvbox Dark': ('#282828', '#32302f', '#3c3836', '#504945', '#ebdbb2', '#bdae93', '#d8a657', '#282828'),
    'Gruvbox Light': ('#fbf1c7', '#f2e5bc', '#fff7d6', '#d5c4a1', '#3c3836', '#665c54', '#9d5800', '#ffffff'),
    'Midnight': ('#191d28', '#202534', '#262c3d', '#3a435b', '#e1e7f5', '#a6b2cb', '#a5b4fc', '#191d28'),
    'Paper': ('#f6f5f1', '#eeede8', '#ffffff', '#d5d4ce', '#292d30', '#60666b', '#356859', '#ffffff'),
}
DEFAULT_THEME = 'Gruvbox Dark'


def apply_theme(app, name):
    name = name if name in THEMES else DEFAULT_THEME
    bg, side, surface, border, text, muted, accent, on_accent = THEMES[name]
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
        QLabel#hero {{ font-size: 30px; font-weight: 600; padding: 12px; }}
        QLabel#welcomeText {{ color: {muted}; font-size: 15px; padding: 8px 0 24px; }}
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
        QToolButton, QPushButton {{ background: {side}; border: 1px solid transparent; border-radius: 8px; padding: 8px 12px; }}
        QToolBar QToolButton {{ padding: 5px 10px; margin: 0; font-size: 13px; }}
        QPushButton#profileSettings {{ padding: 0; background: transparent; border: 1px solid {border}; border-radius: 9px; }}
        QPushButton#stepButton, QPushButton#stepButton:hover, QPushButton#stepButton:pressed {{ padding: 0; background: transparent; border: none; font-size: 20px; color: {text}; }}
        QPushButton#stepButton:hover {{ color: {accent}; }}
        QToolButton:hover, QPushButton:hover {{ background: {surface}; border-color: {border}; }}
        QPushButton#vaultAction, QPushButton#closeFile {{ background: transparent; border: none; padding: 0; font-size: 21px; }}
        QPushButton#vaultAction:hover, QPushButton#closeFile:hover {{ background: {surface}; color: {accent}; }}
        QPushButton#vaultAction::menu-indicator {{ image: none; width: 0; }}
        QPushButton#primary {{ background: {accent}; color: {on_accent}; padding: 12px 22px; font-weight: 600; }}
        QLineEdit, QComboBox {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; padding: 9px; selection-background-color: {accent}; selection-color: {on_accent}; }}
        QLineEdit:focus, QComboBox:focus {{ border-color: {accent}; }}
        QListWidget {{ background: transparent; border: none; outline: none; padding: 4px 0; }}
        QListWidget::item {{ padding: 10px 12px; margin: 2px 0; border-radius: 7px; }}
        QListWidget::item:hover {{ background: {surface}; }}
        QListWidget::item:selected {{ background: {accent}; color: {on_accent}; }}
        QTreeWidget {{ background: {side}; border: none; outline: none; padding: 2px; }}
        QTreeWidget::item {{ border: none; padding: 0; background: transparent; }}
        QTreeWidget::item:selected, QTreeWidget::item:hover {{ background: transparent; }}
        QTreeWidget::branch, QTreeWidget::branch:selected {{ background: {side}; }}
        QTreeView#pickerFiles {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; padding: 6px; outline: none; }}
        QTreeView#pickerFiles::item {{ padding: 5px 6px; border: none; border-radius: 6px; }}
        QDialog#filePicker QListWidget::item {{ padding: 7px 8px; margin: 1px 0; }}
        QDialog#filePicker QLineEdit, QDialog#filePicker QComboBox {{ padding: 6px 8px; }}
        QDialog#filePicker QPushButton#primary {{ padding: 8px 16px; }}
        QTreeView#pickerFiles::item:selected {{ background: {accent}; color: {on_accent}; }}
        QHeaderView::section {{ background: {surface}; color: {muted}; border: none; border-bottom: 1px solid {border}; padding: 8px; }}
        QPushButton#pickerNavigation {{ background: transparent; border: none; padding: 0; font-size: 20px; }}
        QMenu {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; padding: 6px; }}
        QMenu::item {{ padding: 8px 16px; border-radius: 6px; }}
        QMenu::item:selected {{ background: {side}; }}
        QPlainTextEdit, QTextBrowser {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; padding: 24px; selection-background-color: {accent}; selection-color: {on_accent}; }}
        QPlainTextEdit {{ font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 15px; }}
        QTabBar#fileTabs::tab {{ background: {side}; color: {muted}; border-radius: 7px; padding: 7px 12px; margin-right: 4px; }}
        QTabBar#fileTabs::tab:selected {{ background: {surface}; color: {text}; }}
        QTabBar#fileTabs::tab:hover {{ color: {accent}; }}
        QTabBar#fileTabs::tear {{ image: none; width: 0; }}
        QScrollArea#tabViewport {{ background: {bg}; border: none; }}
        QPushButton#tabScrollArrow {{ background: {bg}; padding: 0; border: none; border-radius: 0; font-size: 20px; }}
        QPushButton#tabScrollArrow:hover {{ color: {accent}; }}
        QPushButton#tabScrollArrow:disabled {{ color: {border}; }}
        QPushButton#markdownTool {{ background: {side}; border: 1px solid transparent; border-radius: 8px; padding: 0; }}
        QPushButton#markdownTool:hover, QPushButton#markdownTool:focus {{ background: {surface}; border-color: {border}; }}
        QPushButton#markdownTool:pressed {{ border-color: {accent}; }}
        QWidget#tabCloseSlot {{ background: transparent; }}
        QPushButton#tabClose {{ background: transparent; border: none; padding: 0; color: {muted}; }}
        QPushButton#tabClose:hover {{ background: {border}; color: {text}; border-radius: 5px; }}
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
        QComboBox QAbstractItemView {{ background: {surface}; selection-background-color: {accent}; selection-color: {on_accent}; }}
    ''')
    return name

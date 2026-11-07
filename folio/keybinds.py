"""Persistent, validated application shortcuts and their settings editor."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QKeySequenceEdit, QPushButton, QScrollArea)
from .controls import ScrollBar

# Stable IDs keep preferences independent of display labels.
COMMANDS = {
    'open_file': ('Open file', 'Ctrl+O'),
    'open_vault': ('Open vault', 'Ctrl+Shift+O'),
    'new_note': ('New note', 'Ctrl+N'),
    'attach': ('Attach file', 'Ctrl+Shift+A'),
    'save': ('Save', 'Ctrl+S'),
    'refresh': ('Refresh', 'F5'),
    'settings': ('Settings', 'Ctrl+,'),
    'quick_switcher': ('Quick switcher', 'Ctrl+Shift+P'),
    'close_file': ('Close file', 'Ctrl+W'),
}
DEFAULTS = {key: default for key, (_, default) in COMMANDS.items()}


def portable(sequence):
    return QKeySequence(sequence).toString(QKeySequence.PortableText)


def validate(bindings):
    used = {}
    reserved = {'Ctrl+C', 'Ctrl+V', 'Ctrl+X', 'Ctrl+A', 'Ctrl+Z', 'Ctrl+Y', 'Ctrl+Shift+Z',
                'Ctrl+Insert', 'Shift+Insert', 'Shift+Delete'}
    for key, value in bindings.items():
        if not value:
            continue
        sequence = QKeySequence(value)
        if sequence.count() != 1 or sequence[0].key() == Qt.Key_unknown:
            return 'Use one key combination per action.'
        chord = sequence[0]
        function = Qt.Key_F1 <= chord.key() <= Qt.Key_F35
        modified = bool(chord.keyboardModifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
        if not function and not modified:
            return 'Use Ctrl, Alt, or Super with a key, or use a function key.'
        normalized = portable(sequence)
        if normalized in reserved:
            return f'{normalized} is reserved for text editing.'
        if normalized in used:
            return f'{COMMANDS[key][0]} and {COMMANDS[used[normalized]][0]} both use {normalized}.'
        used[normalized] = key
    return ''


def load_bindings(settings):
    bindings = {key: portable(settings.value('shortcuts/'+key, default)) for key, default in DEFAULTS.items()}
    return DEFAULTS.copy() if validate(bindings) else bindings


class KeybindPanel(QWidget):
    def __init__(self, bindings):
        super().__init__()
        self.editors = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setVerticalScrollBar(ScrollBar(Qt.Vertical, scroll))
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 8, 0)
        rows.setSpacing(12)
        for key, (label, default) in COMMANDS.items():
            row = QHBoxLayout()
            labels = QVBoxLayout()
            labels.setSpacing(2)
            labels.addWidget(QLabel(label))
            hint = QLabel('Default: '+QKeySequence(default).toString(QKeySequence.NativeText))
            hint.setObjectName('muted')
            labels.addWidget(hint)
            row.addLayout(labels, 1)
            editor = QKeySequenceEdit(QKeySequence(bindings[key]))
            editor.setMaximumSequenceLength(1)
            editor.setClearButtonEnabled(True)
            editor.setFixedWidth(170)
            editor.setAccessibleName(label+' shortcut')
            editor.keySequenceChanged.connect(self.check)
            self.editors[key] = editor
            row.addWidget(editor)
            reset = QPushButton('↺')
            reset.setObjectName('keyReset')
            reset.setFixedSize(28, 30)
            reset.setToolTip('Restore '+label+' default')
            reset.setAccessibleName('Restore '+label+' default')
            reset.clicked.connect(lambda checked=False, k=key: self.editors[k].setKeySequence(QKeySequence(DEFAULTS[k])))
            row.addWidget(reset)
            rows.addLayout(row)
        rows.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.error = QLabel('')
        self.error.setWordWrap(True)
        self.error.setObjectName('keybindError')
        layout.addWidget(self.error)
        restore = QPushButton('Restore all defaults')
        restore.clicked.connect(self.reset_all)
        layout.addWidget(restore, alignment=Qt.AlignLeft)

    def values(self):
        return {key: portable(editor.keySequence()) for key, editor in self.editors.items()}

    def check(self, *_):
        message = validate(self.values())
        self.error.setText(message)
        return not message

    def reset_all(self):
        for key, default in DEFAULTS.items():
            self.editors[key].setKeySequence(QKeySequence(default))
        self.check()

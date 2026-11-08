"""Quick opening and selection-aware Markdown commands."""
from PySide6.QtCore import Qt, QTimer, QThreadPool
from PySide6.QtGui import QTextCursor, QTextDocument, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QGridLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QLabel, QWidget, QPushButton)
from .search import Search


class QuickSwitcher(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle('Quick switcher' + (' · '+window.shortcut_label('quick_switcher') if window.shortcut_label('quick_switcher') else ''))
        self.resize(620, 440)
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText('Search filenames and note contents…')
        layout.addWidget(self.query)
        self.results = QListWidget()
        layout.addWidget(self.results)
        self.hint = QLabel('Type to search · ↑ ↓ to select · Enter to open · Esc to close')
        self.hint.setObjectName('muted')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.search)
        self.query.textChanged.connect(self.queue_search)
        self.query.installEventFilter(self)
        self.query.returnPressed.connect(self.open_current)
        self.results.itemActivated.connect(self.open_current)
        self.generation, self.jobs = 0, {}
        self.search()

    def invalidate_search(self):
        self.generation += 1
        for job in self.jobs.values():
            job.cancelled.set()

    def queue_search(self):
        self.invalidate_search()
        self.results.clear()
        self.hint.setText('Searching…')
        self.timer.start()

    def search(self):
        self.timer.stop()
        self.invalidate_search()
        job = Search(self.generation, list(self.window.vaults.values()), self.query.text().strip().casefold())
        job.signals.finished.connect(self.received)
        self.jobs[self.generation] = job
        QThreadPool.globalInstance().start(job)

    def received(self, generation, snapshots):
        self.jobs.pop(generation, None)
        if generation != self.generation:
            return
        self.results.clear()
        limited = False
        for key, (names, _, partial) in snapshots.items():
            limited |= partial or len(names) > 300
            for name in names[:300]:
                item = QListWidgetItem(f'{name}  ·  {self.window.vaults[key].root.name}')
                item.setData(Qt.UserRole, (key, name))
                self.results.addItem(item)
        self.results.setCurrentRow(0)
        if limited:
            self.hint.setText('Search results are limited. Try a more specific query.')
        elif not self.results.count():
            self.hint.setText('No matching files.' if self.window.vaults else 'Open a vault to search its files.')
        else:
            self.hint.setText('↑ ↓ to select · Enter to open · Esc to close')

    def eventFilter(self, watched, event):
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            row = self.results.currentRow() + (1 if event.key() == Qt.Key_Down else -1)
            self.results.setCurrentRow(max(0, min(row, self.results.count()-1)))
            return True
        return super().eventFilter(watched, event)

    def open_current(self, *_):
        item = self.results.currentItem()
        if item:
            key, name = item.data(Qt.UserRole)
            self.window.open_reference(key, name)
            self.accept()

    def done(self, code):
        self.timer.stop()
        self.invalidate_search()
        super().done(code)


def format_markdown(editor, command):
    cursor = editor.textCursor()
    cursor.beginEditBlock()
    if command in {'bold', 'italic', 'code', 'link'}:
        selected = cursor.selectedText().replace('\u2029', '\n')
        before, after = {'bold': ('**', '**'), 'italic': ('*', '*'),
                         'code': ('`', '`'), 'link': ('[', '](https://)')}[command]
        start = cursor.selectionStart()
        text = selected or ('link text' if command == 'link' else 'text')
        cursor.insertText(before + text + after)
        cursor.setPosition(start+len(before))
        cursor.setPosition(start+len(before)+len(text), QTextCursor.KeepAnchor)
    else:
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        cursor.setPosition(start)
        cursor.movePosition(QTextCursor.StartOfBlock)
        beginning = cursor.position()
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        # Include all content of the final selected line.
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        text = cursor.selectedText().replace('\u2029', '\n')
        prefix = {'heading': '## ', 'list': '- ', 'task': '- [ ] ', 'quote': '> '}[command]
        cursor.insertText('\n'.join(prefix+line for line in text.split('\n')))
    cursor.endEditBlock()
    editor.setTextCursor(cursor)
    editor.setFocus()


class FindReplace(QWidget):
    """Literal, case-insensitive search within the active editor."""
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.query = QLineEdit()
        self.query.setPlaceholderText('Find in this file')
        self.query.setAccessibleName('Find in this file')
        self.replacement = QLineEdit()
        self.replacement.setPlaceholderText('Replace with')
        self.replacement.setAccessibleName('Replace with')
        self.count = QLabel()
        layout.addWidget(self.query, 0, 0)
        layout.addWidget(self.replacement, 1, 0)
        layout.addWidget(self.count, 1, 3)
        self.buttons = []
        for label, row, column, callback in [
            ('Previous', 0, 1, lambda: self.navigate(backward=True)),
            ('Next', 0, 2, self.navigate),
            ('Close', 0, 3, self.dismiss),
            ('Replace', 1, 1, self.replace),
            ('Replace all', 1, 2, self.replace_all),
        ]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, action=callback: action())
            layout.addWidget(button, row, column)
            if callback != self.dismiss:
                self.buttons.append(button)
        self.counter = QTimer(self)
        self.counter.setSingleShot(True)
        self.counter.setInterval(100)
        self.counter.timeout.connect(self.update_count)
        editor.textChanged.connect(self.schedule_count)
        self.query.textChanged.connect(self.schedule_count)
        self.query.returnPressed.connect(self.navigate)
        self.replacement.returnPressed.connect(self.replace)
        QShortcut(QKeySequence('Esc'), self, self.dismiss, context=Qt.WidgetWithChildrenShortcut)
        self.hide()

    def open(self):
        selected = self.editor.textCursor().selectedText()
        if selected and '\u2029' not in selected:
            self.query.setText(selected)
        self.show()
        self.query.setFocus()
        self.query.selectAll()
        self.schedule_count()

    def dismiss(self):
        self.hide()
        self.counter.stop()
        self.editor.setFocus()

    def schedule_count(self):
        if self.isVisible():
            self.counter.start()

    def matches(self):
        query = self.query.text()
        if query:
            document = self.editor.document()
            match = document.find(query)
            while not match.isNull():
                yield match
                match = document.find(query, match)

    def update_count(self):
        count = sum(1 for _ in self.matches())
        self.count.setText(f'{count} match' if count == 1 else f'{count} matches')
        for button in self.buttons:
            button.setEnabled(bool(count))

    def navigate(self, *, backward=False):
        query = self.query.text()
        if not query:
            return
        document = self.editor.document()
        flags = QTextDocument.FindBackward if backward else QTextDocument.FindFlags()
        match = document.find(query, self.editor.textCursor(), flags)
        if match.isNull():
            start = QTextCursor(document)
            if backward:
                start.movePosition(QTextCursor.End)
            match = document.find(query, start, flags)
        if not match.isNull():
            self.editor.setTextCursor(match)
            self.editor.ensureCursorVisible()

    def replace(self):
        cursor = self.editor.textCursor()
        query = self.query.text()
        if not query:
            return
        start = QTextCursor(self.editor.document())
        start.setPosition(cursor.selectionStart())
        match = self.editor.document().find(query, start)
        if (not match.isNull() and match.selectionStart() == cursor.selectionStart()
                and match.selectionEnd() == cursor.selectionEnd()):
            match.insertText(self.replacement.text())
            self.editor.setTextCursor(match)
        self.navigate()

    def replace_all(self):
        ranges = [(match.selectionStart(), match.selectionEnd()) for match in self.matches()]
        if not ranges:
            return
        cursor = QTextCursor(self.editor.document())
        cursor.beginEditBlock()
        replacement = self.replacement.text()
        for start, end in reversed(ranges):
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.KeepAnchor)
            cursor.insertText(replacement)
        cursor.endEditBlock()

"""Cancellable, bounded search outside the GUI thread."""
from threading import Event
from PySide6.QtCore import QObject, Signal, QRunnable


class SearchSignals(QObject):
    finished = Signal(int, object)


class Search(QRunnable):
    def __init__(self, generation, vault, query):
        super().__init__()
        self.generation, self.vault, self.query = generation, vault, query
        self.cancelled = Event()
        self.signals = SearchSignals()

    def run(self):
        try:
            if isinstance(self.vault, list):
                result = {}
                for vault in self.vault:
                    if self.cancelled.is_set():
                        break
                    try:
                        result[str(vault.root)] = vault.scan(self.query, self.cancelled.is_set)
                    except (OSError, ValueError):
                        result[str(vault.root)] = ([], [], True)
            else:
                result = self.vault.scan(self.query, self.cancelled.is_set)
        except (OSError, ValueError):
            result = ([], [], True)
        self.signals.finished.emit(self.generation, result)


class Backlinks(QRunnable):
    def __init__(self, generation, vault, name):
        super().__init__()
        self.generation, self.vault, self.name = generation, vault, name
        self.cancelled = Event()
        self.signals = SearchSignals()

    def run(self):
        try:
            result = self.vault.backlinks(self.name, self.cancelled.is_set)
        except (OSError, ValueError):
            result = []
        self.signals.finished.emit(self.generation, result)

"""Regression coverage for Trash completion and browser refresh."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QMessageBox
from folio.app import Window


class DeleteUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope,
                          str(Path(self.temp.name) / 'config'))
        self.root = Path(self.temp.name) / 'vault'
        (self.root / 'Folder').mkdir(parents=True)
        (self.root / 'Folder/note.md').write_text('# Keep me', encoding='utf-8')
        self.window = Window()
        self.addCleanup(self.window.close)
        self.window.load_vault(self.root)

    def browser_paths(self):
        def walk(parent):
            for i in range(parent.childCount()):
                child = parent.child(i)
                yield child.data(0, Qt.UserRole)
                yield from walk(child)
        return set(walk(self.window.files.invisibleRootItem()))

    def check_success(self, relative, tuple_result):
        self.window.reveal_entry('Folder/note.md')
        self.window.editor.setPlainText('# Saved before trash')
        self.window.reveal_entry(relative)

        def trash(path):
            target = Path(self.temp.name) / 'trashed'
            Path(path).rename(target)
            return (True, str(target)) if tuple_result else True

        with patch('folio.app.QMessageBox.question', return_value=QMessageBox.Yes), \
                patch('folio.app.QFile.moveToTrash', side_effect=trash), \
                patch.object(self.window, 'error') as error:
            self.window.delete_entry()
            error.assert_not_called()
        self.assertNotIn(relative, self.browser_paths())
        self.assertNotIn('Folder/note.md', self.browser_paths())
        self.assertIsNone(self.window.current)
        self.assertFalse(self.window.dirty)
        self.assertEqual(self.window.pages.currentIndex(), 0)
        target = Path(self.temp.name) / 'trashed'
        note = target / 'note.md' if relative == 'Folder' else target
        self.assertEqual(note.read_text(), '# Saved before trash')

    def test_boolean_result_refreshes_deleted_note(self):
        self.check_success('Folder/note.md', False)

    def test_boolean_result_refreshes_deleted_folder_and_closes_child(self):
        self.check_success('Folder', False)

    def test_tuple_result_remains_supported(self):
        self.check_success('Folder', True)

    def test_failed_trash_keeps_note_visible_and_open(self):
        self.window.reveal_entry('Folder/note.md')
        with patch('folio.app.QMessageBox.question', return_value=QMessageBox.Yes), \
                patch('folio.app.QFile.moveToTrash', return_value=False), \
                patch.object(self.window, 'error') as error:
            self.window.delete_entry()
            error.assert_called_once()
        self.assertIn('Folder/note.md', self.browser_paths())
        self.assertEqual(self.window.current, 'Folder/note.md')
        self.assertTrue((self.root / 'Folder/note.md').exists())

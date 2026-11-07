import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, QThreadPool
from PySide6.QtWidgets import QApplication
from folio.app import Window


class OpenFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_direct_open_reuses_vault_and_opens_parent_for_external_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp+'/config')
            root = Path(tmp)/'vault'
            (root/'Nested').mkdir(parents=True)
            (root/'Nested/note.txt').write_text('First')
            external = Path(tmp)/'other'
            external.mkdir()
            (external/'external.txt').write_text('Second')
            w = Window()
            try:
                w.load_vault(root)
                w.open_file_path(root/'Nested/note.txt')
                self.assertEqual(len(w.vaults), 1)
                self.assertEqual(w.current, 'Nested/note.txt')
                w.editor.setPlainText('Saved before opening')
                w.open_file_path(external/'external.txt')
                self.assertEqual((root/'Nested/note.txt').read_text(), 'Saved before opening')
                self.assertEqual(len(w.vaults), 2)
                self.assertEqual(w.current, 'external.txt')
                self.assertEqual(w.editor.toPlainText(), 'Second')
                with patch('folio.app.QFileDialog.getOpenFileName', return_value=('', '')):
                    w.choose_file()
                self.assertEqual(w.current, 'external.txt')
                shortcuts = [action.shortcut().toString() for action in w.actions()]
                self.assertIn('Ctrl+O', shortcuts)
                self.assertIn('Ctrl+Shift+O', shortcuts)
            finally:
                w.close()
                QThreadPool.globalInstance().waitForDone(3000)

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from folio.app import Window
from folio.productivity import QuickSwitcher


class MultiVaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.temp.name+'/settings')
        self.a, self.b = Path(self.temp.name)/'Ideas', Path(self.temp.name)/'Projects'
        for folder, text in [(self.a, '# Alpha needle'), (self.b, '# Beta needle')]:
            folder.mkdir()
            (folder/'note.md').write_text(text)
        self.window = Window()
        self.addCleanup(self.window.close)
        self.window.load_vault(self.a)
        self.window.reveal_entry('note.md')

    def test_same_filename_saves_in_correct_vault(self):
        w = self.window
        w.editor.setPlainText('# Changed alpha')
        w.load_vault(self.b)
        self.assertEqual(w.files.topLevelItemCount(), 2)
        self.assertEqual(w.document_vault.root, self.a)
        self.assertTrue(w.save())
        self.assertEqual((self.a/'note.md').read_text(), '# Changed alpha')
        self.assertEqual((self.b/'note.md').read_text(), '# Beta needle')
        w.reveal_entry('note.md')
        self.assertEqual(w.document_vault.root, self.b)
        self.assertEqual(w.editor.toPlainText(), '# Beta needle')
        w.editor.setPlainText('# Changed beta')
        w.close_vault(str(self.a))
        self.assertEqual(w.current, 'note.md')
        self.assertEqual(w.document_vault.root, self.b)
        w.close_vault(str(self.b))
        self.assertEqual((self.b/'note.md').read_text(), '# Changed beta')
        self.assertEqual(w.files.topLevelItemCount(), 0)
        self.assertIsNone(w.current)
        self.assertTrue(self.a.exists() and self.b.exists())

    def test_duplicate_roots_and_restore_and_failed_close(self):
        w = self.window
        w.load_vault(self.b)
        w.load_vault(self.a)
        self.assertEqual(len(w.vaults), 2)
        self.assertEqual(w.files.topLevelItemCount(), 2)
        w.reveal_entry('note.md')
        with patch.object(w, 'save', return_value=False):
            w.close_vault(str(self.a))
        self.assertEqual(len(w.vaults), 2)
        w.close()
        restored = Window()
        self.addCleanup(restored.close)
        self.assertEqual(set(restored.vaults), {str(self.a), str(self.b)})
        restored.close_vault(str(self.a))
        restored.close_vault(str(self.b))
        empty = Window()
        self.addCleanup(empty.close)
        self.assertEqual(empty.files.topLevelItemCount(), 0)

    def test_search_and_create_target_active_root(self):
        w = self.window
        w.load_vault(self.b)
        with patch('folio.app.QInputDialog.getText', return_value=('New idea', True)):
            w.new_note()
        self.assertTrue((self.b/'New idea.md').exists())
        self.assertFalse((self.a/'New idea.md').exists())
        switcher = QuickSwitcher(w)
        self.addCleanup(switcher.reject)
        switcher.query.setText('needle')
        switcher.search()
        deadline = time.monotonic() + 3
        while switcher.jobs and time.monotonic() < deadline:
            self.app.processEvents()
        self.assertFalse(switcher.jobs)
        self.assertEqual(switcher.results.count(), 2)

    def test_restart_keeps_vaults_collapsed_even_when_restoring_a_tab(self):
        w = self.window
        w.load_vault(self.b)
        w.settings.setValue('session/restore', True)
        for index in range(w.files.topLevelItemCount()):
            w.files.topLevelItem(index).setExpanded(False)
        w.close()

        restored = Window()
        self.addCleanup(restored.close)
        self.app.processEvents()
        self.assertEqual(restored.document_vault.root, self.a)
        self.assertEqual(restored.current, 'note.md')
        self.assertEqual(restored.files.topLevelItemCount(), 2)
        for index in range(restored.files.topLevelItemCount()):
            self.assertFalse(restored.files.topLevelItem(index).isExpanded())

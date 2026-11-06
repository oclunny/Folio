"""Large vaults must not recursively populate the desktop tree."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, QThreadPool
from PySide6.QtWidgets import QApplication
from folio.app import Window
from folio.vault import Vault


class LargeVaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'vault'
        (self.root / 'Projects' / 'Deep').mkdir(parents=True)
        (self.root / 'Projects/Deep/idea.md').write_text('needle in a note')
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.temp.name + '/config')

    def test_open_only_reads_top_level_and_expansion_loads_next_level(self):
        window = Window()
        self.addCleanup(window.close)
        with patch.object(Vault, 'entries', autospec=True, wraps=None) as entries:
            # Use the real implementation while recording directories read.
            entries.side_effect = lambda vault, folder='.', limit=2000: real_entries(vault, folder, limit)
            window.load_vault(self.root)
            self.assertEqual([call.args[1] for call in entries.call_args_list], ['.'])
        project = window.files.topLevelItem(0).child(0)
        self.assertEqual(project.childCount(), 0)
        window.expanded_paths.add('Projects')
        window.refresh()
        project = window.files.topLevelItem(0).child(0)
        self.assertEqual(project.child(0).text(0), 'Deep')
        self.assertEqual(project.child(0).childCount(), 0)

    def test_scan_prunes_hidden_generated_and_symlink_folders(self):
        for folder in ['.cache', 'node_modules']:
            (self.root / folder).mkdir()
            (self.root / folder / 'hidden.md').write_text('needle')
        (self.root / 'alias').symlink_to(self.root / 'Projects', target_is_directory=True)
        names, _, limited = Vault(self.root).scan('needle')
        self.assertEqual(names, ['Projects/Deep/idea.md'])
        self.assertFalse(limited)
        self.assertTrue(Vault(self.root).scan('needle', limit=1)[2])
        self.assertTrue(Vault(self.root).scan('needle', cancelled=lambda: True)[2])

    def test_background_search_and_switch_ignore_stale_results(self):
        window = Window()
        self.addCleanup(window.close)
        window.load_vault(self.root)
        window.search.setText('needle')
        window.refresh()
        deadline = time.monotonic() + 3
        while window.search_jobs and time.monotonic() < deadline:
            self.app.processEvents()
        self.assertFalse(window.search_jobs)
        self.assertEqual(window.files.topLevelItem(0).child(0).child(0).child(0).text(0), 'idea.md')
        old_generation = window.search_generation
        other = Path(self.temp.name) / 'other'
        other.mkdir()
        window.load_vault(other)
        window.search_finished(old_generation, (['stale.md'], [], False))
        self.assertEqual(window.files.topLevelItem(0).childCount(), 0)
        QThreadPool.globalInstance().waitForDone(3000)


real_entries = Vault.entries

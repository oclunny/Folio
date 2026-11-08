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
from folio.productivity import QuickSwitcher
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
        switcher = QuickSwitcher(window)
        self.addCleanup(switcher.reject)
        switcher.query.setText('needle')
        switcher.search()
        deadline = time.monotonic() + 3
        while switcher.jobs and time.monotonic() < deadline:
            self.app.processEvents()
        self.assertFalse(switcher.jobs)
        self.assertEqual(switcher.results.count(), 1)
        self.assertIn('Projects/Deep/idea.md', switcher.results.item(0).text())
        self.assertFalse(window.files.topLevelItem(0).child(0).isExpanded())
        old_generation = switcher.generation
        switcher.query.setText('different query')
        switcher.received(old_generation, {str(self.root): (['stale.md'], [], False)})
        self.assertEqual(switcher.results.count(), 0)
        QThreadPool.globalInstance().waitForDone(3000)


real_entries = Vault.entries

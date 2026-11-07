import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import QSettings
from folio.file_picker import FilePicker
from folio.controls import OptionCombo


class FilePickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'Folder').mkdir()
        (self.root/'note.md').write_text('# Note')
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(self.root/'settings'))

    def test_select_file_and_remember_directory(self):
        picker = FilePicker(directory=str(self.root))
        self.addCleanup(picker.close)
        self.assertIsInstance(picker.filter, OptionCombo)
        picker.filename.setText('note.md')
        picker.accept_selection()
        self.assertEqual(picker.result(), QDialog.Accepted)
        self.assertEqual(picker.result_path, str(self.root/'note.md'))
        self.assertEqual(QSettings('Folio', 'Folio').value('picker/directory'), str(self.root))

    def test_folder_selection_and_file_mode_navigation(self):
        picker = FilePicker(directory=str(self.root))
        self.addCleanup(picker.close)
        picker.filename.setText('Folder')
        picker.accept_selection()
        self.assertEqual(picker.directory, self.root/'Folder')
        self.assertEqual(picker.result_path, '')
        folder = FilePicker(directory=str(self.root), folder_mode=True)
        self.addCleanup(folder.close)
        folder.filename.setText('Folder')
        folder.accept_selection()
        self.assertEqual(folder.result_path, str(self.root/'Folder'))

    def test_filter_and_invalid_file(self):
        picker = FilePicker(directory=str(self.root), filters='All files (*);;Notes (*.md *.txt)')
        self.addCleanup(picker.close)
        picker.filter.setCurrentIndex(1)
        self.assertEqual(picker.model.nameFilters(), ['*.md', '*.txt'])
        picker.filename.setText('missing.md')
        with patch('folio.file_picker.QMessageBox.warning') as warning:
            picker.accept_selection()
        warning.assert_called_once()
        self.assertEqual(picker.result_path, '')

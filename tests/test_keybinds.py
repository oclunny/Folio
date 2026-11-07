import os
import tempfile
import unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtWidgets import QApplication, QListWidget
from folio.app import Window
from folio.preferences import Preferences
from folio.keybinds import DEFAULTS, validate


class KeybindTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.temp.name)
        self.window = Window()
        self.addCleanup(self.window.close)

    def test_rebind_triggers_new_keys_and_persists(self):
        w = self.window
        dialog = Preferences(w)
        dialog.keybinds.editors['save'].setKeySequence(QKeySequence('Ctrl+Alt+S'))
        self.assertEqual(w.shortcut_label('save'), 'Ctrl+Alt+S')
        w.show()
        w.activateWindow()
        QTest.qWait(30)
        spy = QSignalSpy(w.command_actions['save'].triggered)
        QTest.keyClick(w, Qt.Key_S, Qt.ControlModifier)
        self.assertEqual(spy.count(), 0)
        QTest.keyClick(w, Qt.Key_S, Qt.ControlModifier | Qt.AltModifier)
        self.assertEqual(spy.count(), 1)
        restored = Window()
        try:
            self.assertEqual(restored.shortcut_label('save'), 'Ctrl+Alt+S')
        finally:
            restored.close()

    def test_conflicts_rejected_and_valid_edits_autosave(self):
        dialog = Preferences(self.window)
        dialog.keybinds.editors['save'].setKeySequence(QKeySequence('Ctrl+O'))
        self.assertFalse(dialog.keybinds.check())
        self.assertEqual(self.window.shortcut_label('save'), 'Ctrl+S')
        self.assertFalse(self.window.settings.contains('shortcuts/save'))
        dialog.keybinds.editors['save'].setKeySequence(QKeySequence('Ctrl+Alt+S'))
        dialog.reject()
        self.assertEqual(self.window.shortcut_label('save'), 'Ctrl+Alt+S')

    def test_disable_and_restore_defaults(self):
        dialog = Preferences(self.window)
        dialog.keybinds.editors['save'].clear()
        self.assertTrue(self.window.command_actions['save'].shortcut().isEmpty())
        dialog = Preferences(self.window)
        dialog.keybinds.reset_all()
        for key, default in DEFAULTS.items():
            self.assertEqual(self.window.command_actions[key].shortcut(), QKeySequence(default))
        self.assertIn('Ctrl+W', self.window.close_button.toolTip())

    def test_capture_and_validation(self):
        dialog = Preferences(self.window)
        dialog.findChild(QListWidget).setCurrentRow(4)
        dialog.show()
        self.app.processEvents()
        editor = dialog.keybinds.editors['save']
        editor.setFocus()
        QTest.keyClick(editor, Qt.Key_S, Qt.ControlModifier | Qt.AltModifier)
        self.assertEqual(editor.keySequence(), QKeySequence('Ctrl+Alt+S'))
        self.assertTrue(dialog.keybinds.check())
        self.assertTrue(validate({'save': 'Ctrl+C'}))
        self.assertTrue(validate({'save': 'A'}))
        self.assertFalse(validate(DEFAULTS))
        dialog.reject()

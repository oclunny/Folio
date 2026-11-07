import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings
from folio.app import Window


class ImagePreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_images_fit_without_changing_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp+'/settings')
            root = Path(tmp)/'vault'
            root.mkdir()
            window = Window()
            self.addCleanup(window.close)
            window.load_vault(root)
            window.show()
            self.app.processEvents()
            expected = None
            for name, width, height in [('wide', 2400, 800), ('portrait', 800, 2400),
                                        ('square', 2000, 2000), ('small', 80, 40),
                                        ('large', 5000, 1000)]:
                with self.subTest(name=name):
                    image = QImage(width, height, QImage.Format_RGB32)
                    image.fill(QColor('#7daea3'))
                    path = root/f'{name}.png'
                    image.save(str(path))
                    window.select_file(path.name)
                    self.app.processEvents()
                    viewer = window.image_preview
                    self.assertIs(window.pages.currentWidget(), viewer)
                    geometry = (window.size(), window.files.width(), window.pages.size())
                    if expected is None:
                        expected = geometry
                    self.assertEqual(geometry, expected)
                    rect = viewer.canvas.image_rect()
                    self.assertTrue(viewer.canvas.rect().contains(rect.toAlignedRect()))
                    self.assertAlmostEqual(rect.width()/rect.height(), width/height, places=2)
                    self.assertLessEqual(max(viewer.canvas.pixmap.width(), viewer.canvas.pixmap.height()), 4096)
            window.resize(960, 640)
            self.app.processEvents()
            viewer = window.image_preview
            self.assertTrue(viewer.canvas.rect().contains(viewer.canvas.image_rect().toAlignedRect()))
            while window.tabs.count() > 1:
                window.close_tab(0)
            window.close_file()
            self.assertTrue(viewer.canvas.pixmap.isNull())

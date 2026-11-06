"""Small, consistent vector icons for vault entries."""
from pathlib import Path
from functools import lru_cache
from PySide6.QtCore import Qt, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

APP_ICONS = {'Editorial': 'folio.png', 'Charcoal tile': 'folio-charcoal.svg'}


def app_icon_name(name):
    if name == 'Green tile':
        return 'Charcoal tile'
    return name if name in APP_ICONS else 'Editorial'


def app_icon(name='Editorial'):
    return QIcon(str(Path(__file__).resolve().parent / 'assets' / APP_ICONS[app_icon_name(name)]))


def file_kind(name, folder=False):
    if folder:
        return 'folder'
    extension = Path(name).suffix.lower()
    return next((kind for kind, extensions in {
        'markdown': {'.md', '.markdown'}, 'text': {'.txt', '.log', '.csv'},
        'image': {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg'},
        'html': {'.html', '.htm'}, 'css': {'.css', '.scss', '.sass'},
        'pdf': {'.pdf'}, 'code': {'.py', '.js', '.ts', '.json', '.yaml', '.toml', '.sh'},
    }.items() if extension in extensions), 'file')


@lru_cache(maxsize=64)
def file_icon(kind, color):
    document = '<path d="M8 3h6l4 4v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M14 3v3a2 2 0 0 0 2 2h2"/>'
    details = {
        'close-vault': '<path d="M5 5h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M9 11l6 6m0-6-6 6"/>',
        'vault': '<path d="m3 7 5 4 4-7 4 7 5-4-2 12H5z M6 22h12"/>',
        'rename': '<path d="m5 16 10-10 3 3-10 10-4 1z M14 7l3 3 M4 22h16"/>',
        'trash': '<path d="M4 6h16M9 6V3h6v3M6 6l1 14h10l1-14M10 10v6m4-6v6"/>',
        'attach': '<path d="m8 13 7-7a3 3 0 0 1 4 4L9 20a5 5 0 0 1-7-7L13 2m-7 13 8-8"/>',
        'settings': '<path d="M4 7h5m4 0h7M4 17h9m4 0h3"/><circle cx="11" cy="7" r="2"/><circle cx="15" cy="17" r="2"/>',
        'folder': '<path d="M5 5h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/>',
        'markdown': document + '<path d="M8 16v-5l3 3 3-3v5 M16 12v5m-1-1 1 1 1-1"/>',
        'text': document + '<path d="M9 12h6m-6 3h6m-6 3h4"/>',
        'image': '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8" cy="9" r="1.5"/><path d="m4 18 5-5 3 3 4-6 5 8"/>',
        'html': '<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-12-2 14"/>',
        'css': '<path d="M5 3h14l-2 17-5 2-5-2z M8 8h8l-1 4H9l1 4 3 1 2-1"/>',
        'pdf': document + '<path d="M9 17v-5h2a1.5 1.5 0 0 1 0 3H9m5-3v5m0-5h2m-2 2h2"/>',
        'code': '<path d="m8 7-5 5 5 5m8-10 5 5-5 5 M14 4l-4 16"/>',
        'file': document,
    }
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><g fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{details[kind]}</g></svg>'
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)

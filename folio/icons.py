"""Small, consistent vector icons for vault entries."""
from pathlib import Path
from functools import lru_cache
from PySide6.QtCore import Qt, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

VIDEO_EXTENSIONS = {'.mp4', '.m4v', '.mov', '.mkv', '.webm', '.avi', '.mpg', '.mpeg', '.ogv', '.wmv', '.m2ts'}

APP_ICONS = {'Editorial': 'folio.png', 'Charcoal tile': 'folio-charcoal-vector.svg', 'Panorama': 'folio-panorama.svg'}


def app_icon_name(name):
    if name == 'Green tile':
        return 'Charcoal tile'
    return name if name in APP_ICONS else 'Editorial'


def app_icon_path(name='Editorial'):
    return Path(__file__).resolve().parent / 'assets' / APP_ICONS[app_icon_name(name)]


def app_icon(name='Editorial'):
    return QIcon(str(app_icon_path(name)))


def file_kind(name, folder=False):
    if folder:
        return 'folder'
    extension = Path(name).suffix.lower()
    return next((kind for kind, extensions in {
        'markdown': {'.md', '.markdown'}, 'text': {'.txt', '.log', '.csv'},
        'image': {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg'},
        'html': {'.html', '.htm'}, 'css': {'.css', '.scss', '.sass'},
        'pdf': {'.pdf'}, 'video': VIDEO_EXTENSIONS, 'code': {'.py', '.js', '.ts', '.json', '.yaml', '.toml', '.sh'},
    }.items() if extension in extensions), 'file')


@lru_cache(maxsize=64)
def file_icon(kind, color):
    document = '<path d="M8 3h6l4 4v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M14 3v3a2 2 0 0 0 2 2h2"/>'
    star = 'm12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-2.9-5.6 2.9 1.1-6.2L3 9.6l6.2-.9z'
    details = {
        'format-heading': '<path d="M4 6v12m9-12v12M4 12h9m3 0a2 2 0 0 1 4 0c0 2-4 3-4 5h4"/>',
        'format-bold': '<path d="M7 5h6a3.5 3.5 0 0 1 0 7H7m0 0h7a3.5 3.5 0 0 1 0 7H7z"/>',
        'format-italic': '<path d="M11 5h8M5 19h8m2-14-6 14"/>',
        'format-code': '<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-12-2 14"/>',
        'format-link': '<path d="m10 13 4-4m-6 7-1 1a3 3 0 0 1-4-4l4-4a3 3 0 0 1 4 0m2 6a3 3 0 0 0 4 0l4-4a3 3 0 0 0-4-4l-1 1"/>',
        'format-list': '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4" cy="6" r=".8"/><circle cx="4" cy="12" r=".8"/><circle cx="4" cy="18" r=".8"/>',
        'format-task': '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="m7 12 3 3 7-7"/>',
        'format-quote': '<path d="M10 8H5v6h5V8zm0 6c0 2-1 3-3 4M19 8h-5v6h5V8zm0 6c0 2-1 3-3 4"/>',
        'star': f'<path d="{star}"/>',
        'star-filled': f'<path fill="{color}" d="{star}"/>',
        'recent': '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>',
        'search': '<circle cx="10.5" cy="10.5" r="5.8"/><path d="m15 15 5 5"/>',
        'sort': '<path d="M4 6h10M4 11h7M4 16h4m11-7v10m-3-3 3 3 3-3"/>',
        'close-vault': '<path d="M5 5h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M9 11l6 6m0-6-6 6"/>',
        'vault': '<path d="m3 7 5 4 4-7 4 7 5-4-2 12H5z M6 22h12"/>',
        'expand-vaults': '<path d="m7 8 5-5 5 5M7 16l5 5 5-5"/>',
        'collapse-vaults': '<path d="m7 4 5 5 5-5M7 20l5-5 5 5"/>',
        'rename': '<path d="m5 16 10-10 3 3-10 10-4 1z M14 7l3 3 M4 22h16"/>',
        'trash': '<path d="M4 6h16M9 6V3h6v3M6 6l1 14h10l1-14M10 10v6m4-6v6"/>',
        'attach': '<path d="m8 13 7-7a3 3 0 0 1 4 4L9 20a5 5 0 0 1-7-7L13 2m-7 13 8-8"/>',
        'settings': '<path d="M4 7h5m4 0h7M4 17h9m4 0h3"/><circle cx="11" cy="7" r="2"/><circle cx="15" cy="17" r="2"/>',
        'profile': '<circle cx="12" cy="7" r="3.5"/><path d="M4 20v-1a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v1"/>',
        'appearance': '<path d="M12 3a9 9 0 1 0 0 18h1.5a2 2 0 0 0 1.5-3.3 1.5 1.5 0 0 1 1.2-2.5H18a3 3 0 0 0 3-3A9 9 0 0 0 12 3Z"/><circle cx="7.5" cy="11.5" r=".6"/><circle cx="10" cy="7.5" r=".6"/><circle cx="15" cy="7.5" r=".6"/>',
        'keyboard': '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M6 9h1m4 0h1m4 0h1M6 13h1m4 0h1m4 0h1M8 16h8"/>',
        'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>',
        'moon': '<path d="M20 15.4A8.5 8.5 0 0 1 8.6 4a8.5 8.5 0 1 0 11.4 11.4Z"/>',
        'vinyl': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2"/><path d="M6 12a6 6 0 0 1 6-6m0 12a6 6 0 0 0 6-6"/>',
        'stars': '<path d="m10 3 1.8 5.2L17 10l-5.2 1.8L10 17l-1.8-5.2L3 10l5.2-1.8L10 3ZM18 14v6m-3-3h6"/><circle cx="19" cy="5" r=".7"/>',
        'snowflake': '<path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 4l3 3 3-3m-6 16 3-3 3 3M4 10l4-1-1-4m10 14-1-4 4-1M4 14l4 1-1 4m10-14-1 4 4 1"/>',
        'coffee': '<path d="M4 8h13v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5V8Zm13 1h2a2 2 0 0 1 0 4h-2M3 21h16M8 3v2m5-2v2"/>',
        'sunrise': '<path d="M3 17h18M6 21h12M7 17a5 5 0 0 1 10 0M12 4v3M4 9l2 2m12 0 2-2"/>',
        'skyline': '<path d="M2 21h20M4 21V12h5v9m0 0V7h6v14m0 0v-7h5v7M12 7V3m0 8v1m0 3v1m5 1h1M5 15h1"/>',
        'flame': '<path d="M12 2c2 4 5 6 5 9 1-.5 1.8-1.5 2-2.5 2 2.5 2 5 1 7.5a8 8 0 0 1-15-1c-1-4 1-6.5 3-8 .1 1.8.6 2.6 1.5 3C11 8 12 5.5 12 2Z"/><path d="M12 13c2 2 3 3 3 5a3 3 0 0 1-6 0c0-1.5 1-3 3-5Z"/>',
        'folder': '<path d="M5 5h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/>',
        'markdown': document + '<path d="M8 16v-5l3 3 3-3v5 M16 12v5m-1-1 1 1 1-1"/>',
        'text': document + '<path d="M9 12h6m-6 3h6m-6 3h4"/>',
        'video': '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/>',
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

# Folio
 Folio is a local-first note-taking app for Linux that brings your notes and files together. Choose a folder as your vault, link your ideas, and attach documents, images, and other files with built-in previews. Your notes stay on your device, under your control.

## Run the desktop MVP

Requires Python 3.10+ and Qt for Python:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m folio
```

To add Folio to your Linux application menu, run `python3 scripts/install_launcher.py` from the project folder after setting up `.venv`. The launcher runs this checkout, so source edits appear the next time you open Folio. Rerun the installer if you move the project.

Choose a folder from the welcome screen or **Settings → Vault & privacy → Open another vault**. Use **Ctrl+N** to create a note. Notes are ordinary UTF-8 Markdown files and save automatically after a short pause; **Ctrl+S** saves immediately.

Included in this first version:

- Folder vaults remembered between sessions
- Markdown editing with side-by-side preview
- Clickable `[[Note title]]` links and incoming link lists
- Search across filenames and note contents
- Attachment imports with collision-safe filenames
- Image, PDF, and plain text previews; other files open in their default application
- Atomic saves, with no account, cloud service, or telemetry

Use **Ctrl+Shift+A** to attach a file, **Ctrl+O** to switch vaults, and **F5** to refresh after external changes. Attachment paths are relative to the vault root. Missing note links display a message; create their target using **New note**.

This is an initial MVP. Synchronization, and distribution packages are not yet implemented. Keep backups of your vault.

## Appearance

Gruvbox Dark is the default theme. In **Settings → Appearance**, pick Gruvbox, Midnight, Paper, Nord, Catppuccin, Solarized, Tokyo Night, or Ember, then choose **Light** or **Dark**. Theme changes apply immediately and save automatically.

Under **Appearance → Application icon**, choose the original **Editorial** icon or **Charcoal tile**. Icon changes apply and save automatically.

## Checks

Settings includes an optional local profile with a display name, bio, and picture. Pictures are cropped and copied into local settings, so the original file can be moved. **Remove** clears the picture and **Clear profile** resets the profile. Profile edits save automatically. Profiles require no account and are never uploaded.

**Editor** controls text size, line wrapping, and autosave delay. **Appearance** controls the side-by-side preview. **Vault & privacy** lets you choose whether to reopen the last vault on startup. Preferences persist on this device.

```sh
python3 -m unittest discover -s tests
```

## Vault browser

The vault appears as a parent folder with expandable subfolders. **Organize** sorts siblings by name (A–Z or Z–A) or modification time (newest or oldest), keeping folders first. Folder modification sorting uses the folder's own filesystem modification time. Sorting is remembered on this device.

The double-chevron button beside **Vault** expands all vault roots. When all roots are open, the same button collapses them while remembering which subfolders were open.

Right-click a folder and select a color for its icon, or choose **Default** to reset it. Colors are stored per vault in Folio's local settings and never change folders on disk. Search expands matching paths. Scrollbar thumbs appear when hovering over a scrollable area and hide when the pointer leaves.

## Creating and closing files

Use the small **+** beside **VAULT** to create a note, text file, or folder, or attach a file. Select a folder first to create inside it; selecting a file uses its containing folder. You can also right-click entries to create or rename them. After renaming or moving an entry, Folio offers to update affected wiki links in the same vault.

The **×** beside an open file closes it after saving changes; **Ctrl+W** does the same. Markdown, TXT, HTML, and CSS files can be edited locally. HTML previews display source text. Use **Settings → Vault & privacy** to add vaults, refresh files, or show the vault in your file manager. Keyboard shortcuts still work without a top toolbar.

Right-click a note, file, or folder and choose **Delete…** to move it to the system Trash after confirmation. Folders include their contents. Folio never falls back to permanent deletion if Trash is unavailable, and the vault root cannot be deleted here.

## Large folders

The browser loads folder contents one level at a time instead of recursively loading the entire vault. Hidden entries and symlinks are omitted. Browsing is limited to 2,000 entries per directory and roughly 5,000 displayed entries, with a visible notice when limited. Search and backlinks use a shared in-memory index. They run in the background and reuse content from unchanged notes. They can find files beyond the browsing limit and skip generated directories such as `node_modules`, `target`, and `venv`. Content search and backlinks index the first 256,000 characters of each Markdown file.

## Multiple vaults

Use **+ → Open another vault…** or **Settings → Vault & privacy → Open another vault…** to add another folder. Each root has a crown icon; opening the same path again selects the existing root. Selecting a root or entry makes that vault the target for new notes, folders, attachments, and file-manager actions. Open documents retain their original vault when you select another root. Search spans all open vaults.

Right-click a crowned root and choose **Close vault**, or use **Close selected vault** in Settings. This removes the root from the workspace without deleting anything. If a document from that vault is open, Folio saves and closes it first; a failed save keeps the vault open. The list of open vaults is remembered when startup restoration is enabled.

## Writing and navigation

- **Quick switcher** in the sidebar (or **Ctrl+Shift+P**) searches filenames and Markdown contents across all open vaults. Type a query, use the arrow keys, and press Enter. It shows up to 300 files per vault.
- The Markdown formatting bar inserts headings, bold, italic, inline code, links, lists, tasks, and quotes. Selected text is wrapped or formatted; actions support undo.
- Click incoming links below a Markdown note to open the referring note. Wiki links with duplicate titles prefer a match beside the current note. If several matches remain, Folio asks which path to open. Use a vault-relative path like `[[Projects/Idea.md]]` or `[[./Idea.md]]` for a note at the vault root.
- Click **Find** or press **Ctrl+F** in an editable file to open Find and Replace. Search is literal and case-insensitive. **Previous** and **Next** wrap around the document. **Replace all** can be undone in one step.
- Use the star beside an open filename to add/remove a favorite. **Favorites** and **Recent** in the sidebar reopen files and remember their vaults. Recent shows up to eight files, with the filename first and the full path available on hover; both lists stay on this device.

## Drag and drop

Drag a file or folder within a vault onto a folder to move it. Dropping onto a file uses that file's parent folder. Existing names are never overwritten, and a folder cannot be moved inside itself. Cross-vault internal moves are currently disabled. Drop regular local files from your file manager onto a vault/folder to copy them in; filename collisions receive a numeric suffix. External folder imports are not supported. Moves and renames update open paths, favorites, and recents. When you accept the wiki-link update, Folio rewrites unambiguous targets and preserves aliases and code examples.

## Automatic refresh

Folio watches open vault roots, expanded directories (up to roughly 300 watch paths), and the open file. External additions/removals update the sidebar; clean open files reload on external edits. If you have unsaved edits, automatic saving pauses after detecting a conflict. Saving compares the disk file again and offers **Save a copy**, **Overwrite**, **Reload from disk**, or **Cancel**. **Save a copy** writes your edits to a uniquely named sibling file and reloads the original from disk if it still exists. **Cancel** keeps your edits in the editor. Atomic saves preserve the existing file’s permission bits. Changes inside collapsed folders appear when expanded. Filesystem watch support depends on the local filesystem.

## Image zoom

Image previews include **−**, **+**, **Fit**, and **100%**. Fit preserves the whole image inside the panel. At larger zoom levels, drag the image to pan; Fit recenters it. Previews remain resolution-limited for responsive navigation and lower memory use. **Open original** opens the source file in your default application.

## Open a file directly

Use **Ctrl+O**, **+ → Open file…**, the welcome screen's **Open a file…**, or **Settings → Vault & privacy → Open file…**. Folio reuses an open vault containing the file; otherwise it adds the file's immediate parent as a lazily browsed vault and opens the file. **Ctrl+Shift+O** opens a vault folder. Files are opened in place, not copied or imported.

## Custom keyboard shortcuts

Open **Settings → Keyboard shortcuts**. Click an action's shortcut and press a new combination. Each row shows the default and a **↺** button to restore it; **Restore all defaults** resets every action. Clearing a binding disables that action's keyboard shortcut while keeping its UI controls available. Valid shortcut changes apply and save automatically. Resolve conflicts before closing Settings to keep those changes.

Bindings use one combination with Ctrl, Alt, or Super, or a function key. Vault-item actions also accept Return, Enter, or Delete. Duplicate app bindings and common text-editing shortcuts (Copy, Paste, Cut, Select All, Undo, and Redo) are rejected. Existing custom bindings take precedence over newly introduced defaults.

### Navigate the vault with the keyboard

| Shortcut | Action |
| --- | --- |
| **Ctrl+Shift+E** | Focus the vault browser |
| **↑ / ↓** | Select the previous or next visible item |
| **← / →** | Collapse or expand a folder, or move to its parent or first child |
| **Enter** | Toggle the selected folder or open the selected file immediately |
| **F2** | Rename the selected item |
| **Delete** | Ask before moving the selected item to Trash |
| **Shift+F10** | Open the selected item’s menu |
| **Ctrl+Alt+E** | Return to the editor |

The vault-item shortcuts work while the browser has focus.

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

This is an initial MVP. Move actions, automatic file watching, external edit conflict detection, synchronization, and distribution packages are not yet implemented. Avoid simultaneous edits to the same note in another application and keep backups of your vault.

## Appearance

Gruvbox Dark is the default theme. Open **Settings** (or **Ctrl+,**) to preview Gruvbox Light, Midnight, or Paper. **Save** remembers your choice between launches; **Cancel** restores your previous theme.

Under **Appearance → Application icon**, choose the original **Editorial** icon or **Charcoal tile**. The icon previews immediately; **Save** remembers it between launches and **Cancel** restores the saved icon.

## Checks

Settings includes an optional local profile with a display name, bio, and picture. Pictures are cropped and copied into local settings, so the original file can be moved. **Remove** clears the picture; **Clear profile** resets the profile. Press **Save** to keep changes. Profiles require no account and are never uploaded.

**Editor** controls text size, line wrapping, and autosave delay. **Appearance** controls the side-by-side preview. **Vault & privacy** lets you choose whether to reopen the last vault on startup. Preferences persist on this device.

```sh
python3 -m unittest discover -s tests
```

## Vault browser

The vault appears as a parent folder with expandable subfolders. **Organize** sorts siblings by name (A–Z or Z–A) or modification time (newest or oldest), keeping folders first. Folder modification sorting uses the folder's own filesystem modification time. Sorting is remembered on this device.

Right-click a folder and select a color for its icon, or choose **Default** to reset it. Colors are stored per vault in Folio's local settings and never change folders on disk. Search expands matching paths. Scrollbar thumbs appear when hovering over a scrollable area and hide when the pointer leaves.

## Creating and closing files

Use the small **+** beside **VAULT** to create a note, text file, or folder, or attach a file. Select a folder first to create inside it; selecting a file uses its containing folder. You can also right-click entries to create or rename them. Rename does not rewrite existing note links.

The **×** beside an open file closes it after saving changes; **Ctrl+W** does the same. Markdown, TXT, HTML, and CSS files can be edited locally. HTML previews display source text. Use **Settings → Vault & privacy** to add vaults, refresh files, or show the vault in your file manager. Keyboard shortcuts still work without a top toolbar.

Right-click a note, file, or folder and choose **Delete…** to move it to the system Trash after confirmation. Folders include their contents. Folio never falls back to permanent deletion if Trash is unavailable, and the vault root cannot be deleted here.

## Large folders

The browser loads folder contents one level at a time instead of recursively loading the entire vault. Hidden entries and symlinks are omitted. Browsing is limited to 2,000 entries per directory and roughly 5,000 displayed entries, with a visible notice when limited. Search is debounced, cancellable, and runs in the background; it stops after 5,000 scanned entries or about 1.5 seconds. Search skips generated directories such as `node_modules`, `target`, and `venv`, and reads at most 256,000 characters per Markdown file. Search and backlinks are bounded and may be incomplete in large vaults; select a smaller vault for complete results.

## Multiple vaults

Use **+ → Open another vault…** or **Settings → Vault & privacy → Open another vault…** to add another folder. Each root has a crown icon; opening the same path again selects the existing root. Selecting a root or entry makes that vault the target for new notes, folders, attachments, and file-manager actions. Open documents retain their original vault when you select another root. Search spans all open vaults.

Right-click a crowned root and choose **Close vault**, or use **Close selected vault** in Settings. This removes the root from the workspace without deleting anything. If a document from that vault is open, Folio saves and closes it first; a failed save keeps the vault open. The list of open vaults is remembered when startup restoration is enabled.

"""Edit the Kindle screen templates (HTML and CSS) from the ingress page.

Your copy of a template lives in the add-on's config folder (templates/), where kindle_html already looks before the built-in files. This module only
manages those files: list, read, save (after a test picture), reset to the built-in file, and restore the last backup.
Only the file names of the built-in templates are accepted, so a request can never name a path.
"""
import os
import threading
import pathlib

MAX_BYTES = 65536
EXTENSIONS = ('.html', '.css')
# Which screen a template belongs to. base.html and kindle.css are shared by all of them, so they are previewed on whichever screen is chosen.
SCREEN_OF = {'main.html': 'main', 'dinner.html': 'dinner', 'home.html': 'home', 'birthdays.html': 'birthdays', 'menu.html': 'menu',
             'cooking.html': 'cooking', 'loading.html': 'loading', 'tyres.html': 'tyres', 'news.html': 'news', 'story.html': 'story'}


class EditorError(ValueError):
    """A request the editor refuses; the text is safe to show to the administrator."""


class Editor:
    def __init__(self, folder, builtin, reload=lambda: None):
        self.folder = pathlib.Path(folder)
        self.backups = self.folder / 'backup'
        self.builtin = pathlib.Path(builtin)
        self.reload = reload   # called after any change so the renderer forgets its cached templates
        self.lock = threading.Lock()

    def names(self):
        return sorted(p.name for p in self.builtin.iterdir() if p.is_file() and p.suffix in EXTENSIONS)

    def check_name(self, name):
        if not isinstance(name, str) or name not in self.names():
            raise EditorError('Unknown template file.')
        return name

    def check_text(self, name, text):
        if not isinstance(text, str):
            raise EditorError('The template text is missing.')
        if '\x00' in text:
            raise EditorError('The template contains an invalid character.')
        if len(text.encode('utf-8')) > MAX_BYTES:
            raise EditorError('The template is too large (limit %d KB).' % (MAX_BYTES // 1024))
        if not text.strip():
            raise EditorError('The template is empty. Use Reset to go back to the built-in file.')
        return text

    def listing(self):
        out = []
        for name in self.names():
            mine = self.folder / name
            out.append({'name': name, 'custom': mine.is_file(), 'backup': (self.backups / name).is_file(), 'screen': SCREEN_OF.get(name, ''),
                        'size': (mine if mine.is_file() else self.builtin / name).stat().st_size})
        return out

    def read(self, name):
        self.check_name(name)
        mine = self.folder / name
        custom = mine.is_file()
        return {'name': name, 'custom': custom, 'text': (mine if custom else self.builtin / name).read_text(encoding='utf-8'),
                'backup': (self.backups / name).is_file()}

    def _write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + '.tmp')
        temp.write_text(text, encoding='utf-8')
        os.replace(temp, path)

    def save(self, name, text, test=None):
        """`test(name, text)` renders a picture with the new text and returns None when it worked or an error text. Nothing is written on an error."""
        self.check_name(name)
        self.check_text(name, text)
        if test:
            error = test(name, text)
            if error:
                raise EditorError('Not saved. The test picture failed: ' + str(error)[:400])
        with self.lock:
            mine = self.folder / name
            if mine.is_file():
                self._write(self.backups / name, mine.read_text(encoding='utf-8'))
            self._write(mine, text)
        self.reload()
        return self.read(name)

    def reset(self, name):
        """Use the built-in file again. Your copy is kept as the backup, so Restore can bring it back."""
        self.check_name(name)
        with self.lock:
            mine = self.folder / name
            if mine.is_file():
                self._write(self.backups / name, mine.read_text(encoding='utf-8'))
                mine.unlink()
        self.reload()
        return self.read(name)

    def restore(self, name):
        """Swap your copy and the backup: the backup becomes your copy, your copy (if any) becomes the new backup."""
        self.check_name(name)
        with self.lock:
            backup, mine = self.backups / name, self.folder / name
            if not backup.is_file():
                raise EditorError('There is no backup for this file.')
            old = mine.read_text(encoding='utf-8') if mine.is_file() else None
            self._write(mine, backup.read_text(encoding='utf-8'))
            if old is None:
                backup.unlink()
            else:
                self._write(backup, old)
        self.reload()
        return self.read(name)

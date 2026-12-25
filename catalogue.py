"""A read-only photo library with a replaceable, local SQLite catalogue."""
import os
import sqlite3
import stat
import time
import uuid
from contextlib import closing
from .libraries import CACHE, Library

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tiff', '.tif'}


def rebuild(item: Library, progress=lambda *args: None):
    root = item.root
    if root.resolve(strict=True) != root or not root.is_dir() or root.parent == root or CACHE.resolve().is_relative_to(root):
        raise ValueError('图库目录不可用或与缓存目录冲突，请检查路径。')
    CACHE.mkdir(parents=True, exist_ok=True)
    temp = CACHE / (uuid.uuid4().hex + '.tmp')
    try:
        with closing(sqlite3.connect(temp)) as db:
            # Only the private staging file uses these pragmas. The live index stays readable.
            db.executescript('''
                PRAGMA journal_mode=OFF;
                PRAGMA synchronous=OFF;
                PRAGMA cache_size=-32768;
                CREATE TABLE info(root TEXT, built INTEGER);
                CREATE TABLE folders(id INTEGER PRIMARY KEY, path TEXT UNIQUE, start INTEGER, total INTEGER, tagstart INTEGER, paired INTEGER);
                CREATE TABLE photos(id INTEGER PRIMARY KEY, folder INTEGER, name TEXT, tagged INTEGER);
            ''')
            count = tags = dirs = 0
            def scan(directory, relative):
                nonlocal count, tags, dirs
                dirs += 1
                fid, first, tagged_first = dirs, count + 1, tags + 1
                children, images, texts = [], [], set()
                with os.scandir(directory) as files:
                    for entry in files:
                        if entry.is_symlink() or (os.name == 'nt' and entry.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            children.append(entry.name)
                        elif entry.is_file(follow_symlinks=False):
                            stem, ext = os.path.splitext(entry.name)
                            if ext.lower() in EXTENSIONS:
                                images.append(entry.name)
                            elif ext.lower() == '.txt' and entry.stat().st_size:
                                texts.add(stem.lower())
                rows = []
                for name in sorted(images, key=str.lower):
                    count += 1
                    has_text = os.path.splitext(name)[0].lower() in texts
                    tags += int(has_text)
                    rows.append((count, fid, name, tags if has_text else None))
                db.executemany('INSERT INTO photos VALUES(?,?,?,?)', rows)
                del rows, images, texts
                progress(dirs, count, tags)
                for child in sorted(children, key=str.lower):
                    scan(directory / child, f'{relative}/{child}' if relative else child)
                db.execute('INSERT INTO folders VALUES(?,?,?,?,?,?)',
                           (fid, relative, first, count - first + 1, tagged_first, tags - tagged_first + 1))
            scan(root, '')
            db.execute('CREATE UNIQUE INDEX tag_no ON photos(tagged) WHERE tagged IS NOT NULL')
            db.execute('INSERT INTO info VALUES(?,?)', (str(root), time.time_ns()))
            db.commit()
        for attempt in range(50):
            try:
                os.replace(temp, item.db)
                break
            except PermissionError:
                if attempt == 49:
                    raise
                time.sleep(0.1)
        return count, tags, dirs
    finally:
        temp.unlink(missing_ok=True)

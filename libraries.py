"""Local library registry. Workflow inputs may reference IDs, never grant access to paths."""
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

import folder_paths

# Store private catalogue data outside custom_nodes and public user folders.
CACHE = (Path(folder_paths.get_system_user_directory('local_tag_gallery'))
         if hasattr(folder_paths, 'get_system_user_directory') else
         Path(folder_paths.get_user_directory()) / '__local_tag_gallery').resolve()
REGISTRY = CACHE / 'libraries.json'
DEFAULT = 'default'
_lock = RLock()


@dataclass(frozen=True)
class Library:
    key: str
    root: Path

    @property
    def db(self):
        return CACHE / f'gallery-{self.key}.sqlite3'


def make_library(path):
    path = Path(path)
    key = hashlib.sha256(os.path.normcase(str(path)).encode()).hexdigest()[:24]
    return Library(key, path)


def load_registry():
    entries = {}
    if REGISTRY.exists():
        paths = json.loads(REGISTRY.read_text('utf-8-sig'))
        if not isinstance(paths, list):
            raise ValueError('libraries.json must contain a list of folder paths')
        for path in paths:
            if isinstance(path, str) and Path(path).is_absolute() and Path(path).parent != Path(path):
                item = make_library(path)
                entries[item.key] = item
    return entries


_libraries = load_registry()


def resolve_library(key=DEFAULT):
    with _lock:
        if not isinstance(key, str) or key not in _libraries:
            raise ValueError('此图库尚未添加，请在本机添加原文件夹后重新选图。')
        return _libraries[key]


def libraries():
    with _lock:
        return list(_libraries.values())


def register(path):
    if not Path(path).is_absolute() or Path(path).drive.startswith('\\\\'):
        raise ValueError('请选择本机文件夹。')
    root = Path(path).resolve(strict=True)
    if not root.is_dir() or root.parent == root:
        raise ValueError('请选一个具体的图片文件夹，不能选择整个磁盘。')
    if CACHE.resolve().is_relative_to(root) or root.is_relative_to(CACHE.resolve()):
        raise ValueError('图库不能包含索引缓存目录，也不能放在缓存目录内。')
    with _lock:
        for item in _libraries.values():
            if root == item.root:
                return item
        item = make_library(root)
        paths = [str(i.root) for i in _libraries.values()]
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = REGISTRY.with_suffix('.tmp')
        tmp.write_text(json.dumps(paths + [str(root)], indent=2, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, REGISTRY)
        _libraries[item.key] = item
        return item

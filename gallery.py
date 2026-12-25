import codecs
import hashlib
import io
import json
import random
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path, PurePosixPath

from PIL import Image, ImageOps

from .catalogue import EXTENSIONS
from .libraries import DEFAULT, resolve_library

PAGE = 48


def library(item, action, folder='', page=1, tagged=True, shuffle=False):
    if not item.db.is_file():
        raise ValueError('尚未建立索引，请点击「更新索引」。')
    with closing(sqlite3.connect(item.db.as_uri() + '?mode=ro', uri=True)) as db:
        root, stamp = db.execute('SELECT * FROM info').fetchone()
        if Path(root) != item.root:
            raise ValueError('图库路径已更改，请更新索引。')
        if action == 'folders':
            rows = db.execute('SELECT path,total,paired FROM folders WHERE total>0 OR path=? ORDER BY id', ('',))
            return dict(root=root, folders=rows.fetchall(), version=str(stamp))
        bounds = db.execute('SELECT start,total,tagstart,paired FROM folders WHERE path=?', (folder,)).fetchone()
        if not bounds:
            raise ValueError('没有找到该目录，请从下拉列表选择。')
        first, total = bounds[2:] if tagged else bounds[:2]
        pages = max(1, (total+PAGE-1)//PAGE)
        page = max(1, min(pages, page))
        offset = (page-1)*PAGE
        ids = random.sample(range(first, first+total), min(total, PAGE)) if shuffle else list(range(first+offset,first+min(total,offset+PAGE)))
        col = 'tagged' if tagged else 'id'
        sql = f'SELECT p.{col},f.path,p.name,p.tagged FROM photos p JOIN folders f ON f.id=p.folder WHERE p.{col} IN ({",".join("?" for _ in ids)})'
        items = {key: [str(PurePosixPath(sub)/name), num is not None] for key, sub, name, num in db.execute(sql,ids)}
        return dict(page=page, pages=pages, total=total, paired=bounds[3], version=str(stamp), items=[items[i] for i in ids])


def photo_path(item, name):
    if not isinstance(name, str) or not name or len(name)>4096 or any(c in name for c in ('\\', ':', '\0')):
        raise ValueError('无效的图库文件。')
    if any(s in ('', '.', '..') or s.endswith((' ', '.')) or Path(s).is_reserved() for s in name.split('/')):
        raise ValueError('文件超出图库范围。')
    path = item.root / name
    if path.suffix.lower() not in EXTENSIONS or not path.is_relative_to(item.root):
        raise ValueError('无效的图片类型。')
    return checked(item, path)


def checked(item, path):
    real = path.resolve(strict=True)
    if real != path or not real.is_relative_to(item.root) or not real.is_file():
        raise ValueError('不读取图库以外的文件或链接。')
    return real


def tags_for(item, path):
    try:
        tag = checked(item, path.with_suffix('.txt'))
        with tag.open('rb') as source:
            raw = source.read(1024*1024+1)
    except FileNotFoundError:
        raise ValueError('这张图没有同名 TXT，请另选一张或补充标签后刷新。') from None
    if len(raw)>1024*1024:
        raise ValueError('标签文件超过 1 MB，请检查文件。')
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = raw.decode('utf-16')
    else:
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('gb18030')
    text = text.strip()
    if not text or '\x00' in text:
        raise ValueError('同名 TXT 为空或不是文本。')
    return text


def read_selection(item, name):
    path = photo_path(item, name)
    text = tags_for(item, path)
    if item.key != DEFAULT:
        name = item.key + "\0" + name
    st = path.stat()
    digest = hashlib.sha256(f'{name}\0{st.st_size}\0{st.st_mtime_ns}\0{text}'.encode()).hexdigest()
    return path, text, digest


def selected(value):
    if not value or not isinstance(value, str):
        raise ValueError('请先在本地标签画廊选一张带 TXT 的图片。')
    data = json.loads(value)
    if not isinstance(data, dict) or not data.get('file'):
        raise ValueError('请先点击一张带 TXT 的图片。')
    path, text, digest = read_selection(resolve_library(data.get('library', DEFAULT)), data['file'])
    if data.get('check') != digest:
        raise ValueError('图片或标签已变化，请重新点选图片确认。')
    return path, text


def thumb(item, name):
    path = photo_path(item, name)
    st = path.stat()
    return thumbnail(path, st.st_mtime_ns, st.st_size)


@lru_cache(maxsize=384)
def thumbnail(path, mtime, size):
    with Image.open(path) as image:
        image.draft('RGB', (300, 360))
        image.thumbnail((300,360), Image.Resampling.LANCZOS, reducing_gap=2)
        image = ImageOps.exif_transpose(image).convert('RGB')
        buf = io.BytesIO()
        image.save(buf, 'JPEG', quality=84)
        return buf.getvalue()


class LocalTagGallery:
    CATEGORY = '本地图库'
    RETURN_TYPES = ('IMAGE', 'STRING')
    RETURN_NAMES = ('图片', '提示词')
    FUNCTION = 'load'
    DESCRIPTION = '选择本地图片，读取同目录下同名 TXT。只输出当前选择，不拼接其他提示词。'

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'selection': ('LOCAL_TAG_PICKER', {})}}

    @classmethod
    def VALIDATE_INPUTS(cls, selection=''):
        try:
            selected(selection)
            return True
        except (ValueError, OSError, TypeError) as err:
            return str(err)

    @classmethod
    def IS_CHANGED(cls, selection=''):
        selected(selection)
        return selection

    def load(self, selection):
        import numpy as np
        import torch
        path, text = selected(selection)
        with Image.open(path) as image:
            rgb = ImageOps.exif_transpose(image).convert('RGB')
            tensor = torch.from_numpy(np.asarray(rgb, dtype=np.float32) / 255.0).unsqueeze(0)
        return tensor, text

"""ComfyUI Local Tag Gallery. No outbound connections or source file writes."""
import asyncio
import ipaddress
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web
from server import PromptServer

from .catalogue import rebuild
from .libraries import DEFAULT, libraries, register, resolve_library
from .gallery import LocalTagGallery, library, read_selection, thumb

NODE_CLASS_MAPPINGS = {'LocalTagGallery': LocalTagGallery}
NODE_DISPLAY_NAME_MAPPINGS = {'LocalTagGallery': '本地标签画廊 · Local Tag Gallery'}
WEB_DIRECTORY = './web'

routes = PromptServer.instance.routes
prefix = '/local-tag-gallery/v1'
states = {}
jobs = {}
choosing = False
scan_lock = asyncio.Lock()
slots = {}


def guard(request):
    try:
        host = urlsplit('//' + request.host).hostname
        local = ipaddress.ip_address(request.remote or '').is_loopback
        origin = request.headers.get('Origin')
        same = not origin or urlsplit(origin).netloc == request.host
    except ValueError:
        raise web.HTTPForbidden() from None
    if (not local or not same
            or host not in ('127.0.0.1', 'localhost', '::1')
            or request.headers.get('Sec-Fetch-Site', 'same-origin') not in ('same-origin', 'none')):
        raise web.HTTPForbidden(text='仅限本机 ComfyUI 访问')


def result(data, status=200):
    return web.json_response(data, status=status, headers={'Cache-Control': 'no-store'})


@routes.get(prefix + '/{action}')
async def gallery_get(request):
    guard(request)
    action, q = request.match_info['action'], request.query
    try:
        if action == 'libraries':
            return result({'libraries': [describe(item) for item in libraries()]})
        item = resolve_library(q.get('library', DEFAULT))
        if action == 'status':
            return result(describe(item))
        if action in ('folders', 'list'):
            data = await asyncio.to_thread(library, item, action, q.get('folder', ''), int(q.get('page','1')),
                                           q.get('tagged') != '0', q.get('shuffle') == '1')
            return result(data)
        if action == 'thumb':
            loop = asyncio.get_running_loop()
            async with slots.setdefault(loop, asyncio.Semaphore(4)):
                jpg = await asyncio.to_thread(thumb, item, q.get('file'))
            return web.Response(body=jpg, content_type='image/jpeg', headers={'Cache-Control':'private, max-age=1800'})
        if action == 'select':
            _, text, check = await asyncio.to_thread(read_selection, item, q.get('file'))
            return result(dict(text=text, check=check))
        raise web.HTTPNotFound()
    except FileNotFoundError:
        return result({'error':'图片已不在原位置，请更新索引。'}, 404)
    except (OSError, sqlite3.Error, ValueError) as err:
        return result({'error': str(err)}, 400)


def describe(item):
    state = states.get(item.key, {})
    return dict(id=item.key, root=str(item.root), ready=item.db.is_file(),
                running=item.key in jobs, count=state.get('count', 0), error=state.get('error', ''))


async def build(item, state):
    try:
        async with scan_lock:
            await asyncio.to_thread(rebuild, item, lambda d, n, t: state.update(count=n))
    except Exception as err:
        state.update(error=str(err))
    finally:
        jobs.pop(item.key, None)


def schedule(item):
    if item.key not in jobs:
        states[item.key] = {}
        jobs[item.key] = asyncio.create_task(build(item, states[item.key]))


def check_write(request):
    guard(request)
    if request.headers.get('X-Local-Gallery') != '1':
        raise web.HTTPForbidden()


@routes.post(prefix + '/refresh')
async def refresh(request):
    check_write(request)
    try:
        item = resolve_library(request.query.get('library', DEFAULT))
        schedule(item)
        return result(describe(item))
    except ValueError as err:
        return result({'error': str(err)}, 400)


def choose_path(proposed):
    child = subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('picker.py'))],
                           input=json.dumps(proposed).encode('ascii'), capture_output=True,
                           timeout=300, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=True)
    data = json.loads(child.stdout)
    if data.get('error'):
        if 'tkinter' in data['error'] or '_tkinter' in data['error']:
            raise ValueError('当前 Python 缺少 Tk，请按 README 在本机配置 libraries.json。')
        raise ValueError(data['error'])
    return data.get('path')


@routes.post(prefix + '/add')
async def add(request):
    global choosing
    check_write(request)
    if choosing:
        return result({'error':'已有选择窗口，请先在 Windows 中完成选择。'}, 409)
    choosing = True
    try:
        payload = await request.json()
        proposed = payload.get('path', '') if isinstance(payload, dict) else None
        if not isinstance(proposed, str) or len(proposed) > 4096:
            raise ValueError('无效的文件夹路径。')
        approved = await asyncio.to_thread(choose_path, proposed)
        if not approved:
            return result({'cancelled': True})
        item = await asyncio.to_thread(register, approved)
        if not item.db.is_file():
            schedule(item)
        return result(describe(item))
    except subprocess.TimeoutExpired:
        return result({'error': '选择窗口已超时，请重新添加。'}, 408)
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        return result({'error':str(err)}, 400)
    finally:
        choosing = False

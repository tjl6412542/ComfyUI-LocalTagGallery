"""Run with ComfyUI's Python from the repository root."""
import asyncio
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image


class GalleryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.a = self.root / 'A'
        self.b = self.root / 'B'
        for folder in (self.a, self.b):
            folder.mkdir()
            Image.new('RGB', (18, 12), 'blue').save(folder / 'sky.png')
            (folder / 'sky.txt').write_text('blue sky, ' + folder.name, encoding='utf-8-sig')
        (self.a / '子目录').mkdir()
        Image.new('RGB', (8, 8)).save(self.a / '子目录' / 'empty.jpg')
        routes = web.RouteTableDef()
        server = SimpleNamespace(PromptServer=SimpleNamespace(instance=SimpleNamespace(routes=routes)))
        paths = SimpleNamespace(get_user_directory=lambda: str(self.root / 'user'))
        spec = importlib.util.spec_from_file_location('test_ltg', Path(__file__).resolve().parents[1] / '__init__.py')
        self.mod = importlib.util.module_from_spec(spec)
        mocks = patch.dict(sys.modules, {'test_ltg': self.mod, 'server': server, 'folder_paths': paths})
        mocks.start()
        self.addCleanup(mocks.stop)
        spec.loader.exec_module(self.mod)
        app = web.Application()
        app.add_routes(routes)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.url = '/local-tag-gallery/v1/'

    async def test_local_api(self):
        async def get(action, **params):
            response = await self.client.get(self.url + action, params=params)
            self.assertEqual(response.status, 200)
            return await response.json()

        self.assertEqual(await get('libraries'), {'libraries': []})
        self.assertEqual((await self.client.get(self.url+'libraries', headers={'Origin': 'https://example.org'})).status, 403)
        self.assertEqual((await self.client.post(self.url+'add', json={})).status, 403)
        self.mod.choose_path = lambda path: path
        async def add(path):
            r = await self.client.post(self.url+'add', json={'path': str(path)}, headers={'X-Local-Gallery': '1'})
            self.assertEqual(r.status, 200)
            data = await r.json()
            await asyncio.gather(*list(self.mod.jobs.values()))
            return data
        self.assertTrue((await add(''))['cancelled'])
        a = (await add(self.a))['id']
        b = (await add(self.b))['id']
        self.assertEqual((await add(self.a))['id'], a)
        self.assertNotEqual(a, b)
        self.assertEqual(len((await get('libraries'))['libraries']), 2)
        self.assertEqual(set(sys.modules['test_ltg.libraries'].load_registry()), {a,b})
        self.assertEqual((await get('list', library=a))['total'], 1)
        self.assertEqual((await get('list', library=a, tagged='0', shuffle='1'))['total'], 2)
        self.assertEqual((await get('list', library=a, folder='子目录'))['total'], 0)
        resp = await self.client.get(self.url+'thumb', params=dict(library=a,file='sky.png'))
        self.assertTrue((await resp.read()).startswith(b'\xff\xd8'))
        picked = await get('select',library=a,file='sky.png')
        self.assertEqual(picked['text'], 'blue sky, A')
        node = self.mod.LocalTagGallery()
        def pick(lib, f='sky.png'):
            return json.dumps(dict(library=lib,file=f,check=picked['check']))
        self.assertIs(node.VALIDATE_INPUTS(pick(a)), True)
        image, text = node.load(pick(a))
        self.assertEqual(tuple(image.shape), (1,12,18,3))
        self.assertEqual(text, picked['text'])
        self.assertIsNot(node.VALIDATE_INPUTS(pick(b)), True)
        for name in ['../B/sky.png', 'sky.txt', str(self.b / 'sky.png'), '子目录/empty.jpg']:
            self.assertIsNot(node.VALIDATE_INPUTS(pick(a,name)), True)
        (self.a / 'sky.txt').write_text('蓝天', encoding='gb18030')
        self.assertIsNot(node.VALIDATE_INPUTS(pick(a)), True)
        self.assertEqual((await get('select',library=a,file='sky.png'))['text'], '蓝天')


if __name__ == '__main__':
    unittest.main()

"""Run the native folder chooser independently of ComfyUI's event loop."""
import json
import sys
from pathlib import Path


def choose(proposed):
    import tkinter as tk
    from tkinter import filedialog, messagebox
    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes('-topmost', True)
        if not proposed:
            return filedialog.askdirectory(parent=root, title='本地标签画廊 · 选择要添加的图片文件夹（包含子目录）', mustexist=True)
        # Never look up an unapproved path or use it as the dialog's starting directory.
        path = Path(proposed)
        if (not path.is_absolute() or path.parent == path or '..' in path.parts or
                path.drive.startswith('\\\\') or any(ord(c)<32 for c in proposed)):
            raise ValueError('请粘贴完整的本地文件夹路径，或使用「添加图库」选择。')
        answer = messagebox.askyesno('本地标签画廊 · 添加图库',
            f'允许 ComfyUI 浏览此文件夹及子目录的图片，并读取对应的同名 TXT 吗？\n\n{path}\n\n原文件只读，索引保存在本机。',
            parent=root, default='no')
        return str(path) if answer else ''
    finally:
        root.destroy()


if __name__ == '__main__':
    try:
        print(json.dumps({'path': choose(json.loads(sys.stdin.buffer.read()))}))
    except Exception as exc:
        print(json.dumps({'error': str(exc)}))

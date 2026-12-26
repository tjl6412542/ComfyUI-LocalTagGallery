# ComfyUI Local Tag Gallery · 本地标签画廊

在 ComfyUI 画布内浏览本地图片，选中一张，直接取出原图和同名 TXT 里的提示词。例如，点击 `sky.png` 就能读到同目录 `sky.txt` 中的 `blue sky, clouds`。适合已经整理过图片和标签的本地图库。

[English guide](README.en.md) · [预览工作流](examples/preview.json)

## 安装

[下载最新安装包](https://github.com/tjl6412542/ComfyUI-LocalTagGallery/releases/latest/download/ComfyUI-LocalTagGallery.zip)，解压到 `ComfyUI/custom_nodes/`。如果使用 Git，也可以在 `ComfyUI/custom_nodes` 目录中运行以下命令。两种方式选一种即可。

```sh
git clone https://github.com/tjl6412542/ComfyUI-LocalTagGallery.git
```

## 快速体验

1. 将插件目录放在 `ComfyUI/custom_nodes/ComfyUI-LocalTagGallery` 下。确认其中直接包含 `__init__.py` 和 `web`，避免套两层目录。重启 ComfyUI 后刷新页面。
2. 准备一个测试文件夹，放入一张图片和一份同名的非空 TXT。用 `http://127.0.0.1:8188` 或 `http://localhost:8188` 打开本机 ComfyUI，端口按实际配置调整。
3. 把 [examples/preview.json](examples/preview.json) 拖入画布，或双击空白处搜索 `LocalTagGallery`。点「＋ 添加图库」，选择文件夹。也可粘贴完整本机路径并按回车，在本机弹窗中确认。
4. 等待首次索引完成。点击缩略图后，节点底部会显示提示词。运行示例可以同时预览图片和文字，全程无需下载模型。

## 接入自己的工作流

| 输出 | 接法 |
| --- | --- |
| 图片 `IMAGE` | 接到预览图像或需要原图的节点。输出为经过 EXIF 方向校正的 RGB 图像，动图只取首帧。 |
| 提示词 `STRING` | 接到 CLIP 文本编码器的 `text` 输入。需要时先把文本框转换为输入端口。只使用标签出图时可以不接图片输出。 |

- 打开画廊默认从全部已建索引的图库及其子目录均衡随机抽取最多 48 张。点「随机一组」换一批，已选图片保持不变。保存了具体子文件夹的工作流会恢复该目录和页码。
- 在左侧选择具体图库后，可以筛选子文件夹、顺序翻页、更新索引或在当前目录及其下级目录内随机抽取。
- 默认筛选带非零字节 TXT 的图片。取消「仅带 TXT」可以浏览未配对的图。执行节点需要有效的图片和非空标签。图片或文字发生变化后请重新点选。
- 每次手动点击有效图片时，「选图即运行」会提交一次**当前整个工作流**。默认关闭，重新打开工作流时仍然关闭。
- 添加、删除或移动文件后点「更新索引」。仅修改已配对 TXT 的内容，重新点图即可。可能有多个图库，每个图库单独建立 SQLite 索引。

## 环境和限制

面向 Windows 本机桌面和中文界面。后端在 ComfyUI 0.42.1、Python 3.12 下验证。使用 ComfyUI 环境已有的 Pillow、NumPy、PyTorch 和 aiohttp，文件选择窗口依赖 Python 的 Tk。没有网站账号、模型或 API 密钥要求。仅支持可信的单机环境，不用于共享服务器、远程代理或公开部署。

支持 JPG、JPEG、PNG、WebP、GIF、BMP、TIF、TIFF。同目录同名不同后缀的图片共用 `.txt`。文本最多 1 MiB，支持 UTF-8、带 BOM 的 UTF-16 和 GB18030。只去除开头结尾的空白，不翻译或自动追加内容。

## 隐私和维护

插件只读选定图库，索引和图库清单位于 ComfyUI 用户数据目录的 `__local_tag_gallery` 子目录。插件不会上传图片或提示词。请只选择愿意让本机 ComfyUI 访问的目录，避免选择整块磁盘。其他工作流节点如何处理输出取决于对应节点。工作流会保存图库标识、相对文件名、校验值和浏览位置，分享前建议移除该节点再添加空白节点。不要分享索引目录和本机清单。

若便携 Python 缺少 Tk，关闭 ComfyUI，手动在上述子目录创建 UTF-8 的 `libraries.json`。内容为本地绝对路径组成的 JSON 数组，例如 `["C:/Pictures/References"]`。重启后点「更新索引」。移除图库时也可先关闭 ComfyUI，备份并编辑清单。索引可以重建，移除清单项后原图和标签不会被删除。

## 开发测试

在仓库根目录使用 ComfyUI 的 Python 运行 `python -B tests/test_gallery.py`。测试只使用临时生成的样本，模拟本机选择对话框，不需要访问个人图库。

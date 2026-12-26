# ComfyUI Local Tag Gallery

Browse local image folders on the canvas and reuse the captions you already have. Select `sky.png` to read `sky.txt` in the same folder. The node returns an RGB `IMAGE` and the original prompt as a `STRING`. No model, online account or API key is required.

[中文说明](README.md) · [Model-free preview workflow](examples/preview.json)

## Install

Extract the [latest release](https://github.com/tjl6412542/ComfyUI-LocalTagGallery/releases/latest/download/ComfyUI-LocalTagGallery.zip) into `ComfyUI/custom_nodes/`, or run the following command in that directory. Keep only one copy installed.

```sh
git clone https://github.com/tjl6412542/ComfyUI-LocalTagGallery.git
```

## Try it

1. Place the repository in `ComfyUI/custom_nodes/ComfyUI-LocalTagGallery` with `__init__.py` directly inside. Restart ComfyUI and refresh the page. Use `localhost` or `127.0.0.1` on the same computer.
2. Drop `examples/preview.json` onto the canvas or search for `LocalTagGallery`. The interface is in Chinese. Click **＋ 添加图库** (add library) and select a folder on the host. You can also paste an absolute local folder path, press Enter and confirm on the host.
3. Wait for indexing. Click a thumbnail to see its caption. Run the preview workflow to see both outputs. For text-to-image, connect the string to the positive CLIP Text Encode node’s `text` input. You can leave the image output disconnected.

| Control | Behavior |
| --- | --- |
| 放大浏览 | Expand the gallery. Press Escape to return. |
| 仅带 TXT | Show images with a nonzero-size TXT sidecar. A valid caption is required for execution. |
| 全部图库 · 随机 | The default view mixes up to 48 images evenly across indexed libraries, including subfolders. A saved subfolder reopens at its saved page. |
| 随机一组 | Draw a fresh batch without changing the selection. Choose a specific library for ordered pages, folder filtering and sampling within that folder. |
| 更新索引 | Rebuild the current library after adding, moving or removing files. For caption edits, reselect the image. |
| 选图即运行 | Queue the entire current workflow on manual selection. Off by default and never saved. |

## Compatibility and privacy

Designed for a trusted single-user Windows desktop. Backend tested with ComfyUI 0.42.1 and Python 3.12. Uses ComfyUI’s existing Python dependencies and Tk for the native dialog. Do not expose the server through a proxy or share it with untrusted clients.

Images can be JPEG, PNG, WebP, GIF, BMP or TIFF. The node uses the first frame, applies EXIF orientation and returns RGB. Captions up to 1 MiB can use UTF-8, UTF-16 with BOM or GB18030. Leading and trailing whitespace is trimmed.

The gallery reads source files without modifying them. It stores paths and SQLite indexes in `__local_tag_gallery` under the ComfyUI user directory. If Tk is unavailable, stop ComfyUI, create `libraries.json` there with a UTF-8 array such as `["C:/Pictures/References"]`, restart and rebuild the index. Back up the list before editing it to remove a folder.

The extension does not upload files. Downstream nodes receive the outputs you connect. Workflows can contain a library identifier, relative paths, selection checksum and browsing state. Replace the gallery with a fresh node before sharing a workflow. Keep the index directory private.

Run `python -B tests/test_gallery.py` with ComfyUI’s Python to test using temporary images and a simulated folder dialog.

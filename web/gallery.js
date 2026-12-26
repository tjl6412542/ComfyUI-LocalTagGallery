import { app } from '../../scripts/app.js';
import { api } from '../../scripts/api.js';

const prefix = '/local-tag-gallery/v1/';
const style = document.createElement('link');
style.rel = 'stylesheet';
style.href = new URL('./gallery.css?v=4', import.meta.url).href;
document.head.appendChild(style);
const fmt = n => Number(n).toLocaleString('zh-CN');
const thumb = (file, version, library) => api.apiURL(prefix + 'thumb?' + new URLSearchParams({file, version, library}));
const norm = path => path.trim().replace(/^"|"$/g, '').replaceAll('\\', '/').replace(/\/+$/, '').toLowerCase();
async function request(action, query={}, options={}) {
    const res = await api.fetchApi(prefix + action + '?' + new URLSearchParams(query), options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw Error(data.error || `图库访问失败 (${res.status})，请确认使用本机地址。`);
    return data;
}

const MIXED = '*';
const GROUP_SIZE = 48;

function shuffle(items) {
    for (let i = items.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [items[i], items[j]] = [items[j], items[i]];
    }
    return items;
}

async function mixedGroup(entries, tagged) {
    const ready = entries.filter(entry => entry.ready);
    const results = await Promise.allSettled(ready.map(entry =>
        request('list', {library:entry.id, folder:'', tagged, shuffle:'1'})
    ));
    const pools = [];
    let total = 0;
    results.forEach((result, i) => {
        if (result.status !== 'fulfilled') return;
        const {items, version, total:count} = result.value;
        total += count;
        const {id, root} = ready[i];
        pools.push(items.map(([file, hasText]) => [file, hasText, id, version, root]));
    });
    if (!pools.length) throw results[0].reason;
    // Round-robin keeps small libraries visible. A depleted pool yields its slots to the others.
    shuffle(pools);
    const items = [];
    for (let i = 0; items.length < Math.min(total, GROUP_SIZE) && i < GROUP_SIZE; i++) {
        for (const pool of pools) {
            if (pool[i]) items.push(pool[i]);
            if (items.length === GROUP_SIZE) break;
        }
    }
    return {items:shuffle(items), total, skipped:entries.length - pools.length};
}

function createGallery(node, inputName) {
    const host = document.createElement('div');
    host.className = 'ltg-host';
    const root = document.createElement('div');
    host.appendChild(root);
    root.className = 'ltg';
    root.innerHTML = `
      <div class="ltg-toolbar">
        <div class="ltg-line"><strong>本地图集</strong><span class="ltg-count"></span><span class="ltg-fill"></span>
          <label class="ltg-auto" title="开启后，每次手动选图将运行当前工作流一次。重新打开时默认关闭。"><input data-id="auto" type="checkbox" autocomplete="off">选图即运行</label>
          <button data-id="refresh" title="添加或移除图片后重新扫描；更新时仍可浏览">更新索引</button>
          <button data-id="expand" class="ltg-expand" title="在大窗口中浏览图库，按 Esc 返回画布">放大浏览</button></div>
        <div class="ltg-line"><input data-id="path" placeholder="粘贴图库路径或子目录，按回车打开" aria-label="图库路径" spellcheck="false"><button data-id="open">打开</button>
          <button data-id="add" class="ltg-primary" title="从 Windows 选择新的图片文件夹，自动包含子目录">＋ 添加图库</button></div>
        <div class="ltg-line"><select data-id="library" aria-label="切换图库" title="切换图库"></select><select data-id="folder" aria-label="子文件夹"></select>
          <label><input data-id="paired" type="checkbox" checked>仅带 TXT</label>
          <button data-id="shuffle" class="ltg-primary">⤨　随机一组</button></div>
      </div>
      <div class="ltg-status" role="status" hidden></div>
      <div class="ltg-viewport"><div class="ltg-grid"></div></div>
      <div class="ltg-line ltg-pager"><button data-id="prev">‹　上一页</button>
        <input data-id="page" type="number" min="1" value="1" aria-label="页码"><span class="ltg-pages"></span><button data-id="go">跳转</button>
        <button data-id="next">下一页　›</button></div>
      <div class="ltg-selection"><img class="ltg-focus" hidden alt="已选图片"><div class="ltg-detail">
        <div class="ltg-line"><strong class="ltg-name">点击图片读取同名 TXT</strong><button data-id="clear">清除</button></div>
        <textarea readonly aria-label="所选图片的提示词" placeholder="选择后可在这里查看标签。点击 ComfyUI 的运行按钮出图。"></textarea>
      </div></div>`;
    const el = s => root.querySelector(s);
    const by = id => el(`[data-id="${id}"]`);
    const status = el('.ltg-status'), grid = el('.ltg-grid'), focus = el('.ltg-focus');
    const name = el('.ltg-name'), text = el('textarea'), path = by('path'), folder = by('folder');
    const page = by('page'), paired = by('paired');
    const libraries = by('library');
    let entries = [], pickedLibrary = '';
    const refreshTitle = by('refresh').title, pathHint = path.placeholder;
    let active = 'default', epoch = 0;
    let base = '', version = '', current = 1, pages = 1, value = '', picked = '', seq = 0, listSeq = 0;
    let removed = false, pollTimer, widget, submitting = false;
    for (const type of ['pointerdown','mousedown','dblclick','keydown','keyup','copy','paste','cut','wheel','contextmenu']) {
        root.addEventListener(type, e => e.stopPropagation());
    }
    function message(msg='', bad=false) {
        status.textContent = msg;
        status.hidden = !msg;
        status.classList.toggle('ltg-error',bad);
    }
    function changed() {
        node.graph?.change?.();
        node.setDirtyCanvas?.(true, true);
        app.extensionManager?.workflow?.activeWorkflow?.changeTracker?.checkState?.();
    }
    function mark() {
        for(const b of grid.children) b.setAttribute('aria-pressed', String(b.dataset.file === picked && b.dataset.library === pickedLibrary));
    }
    function clear(notify=true) {
        ++seq;
        value = picked = pickedLibrary = text.value = '';
        focus.hidden = true;
        focus.removeAttribute('src');
        name.textContent = '点击图片读取同名 TXT'; name.title = '';
        text.classList.remove('ltg-error');
        mark();
        if (notify) changed();
    }
    async function select(file, library, stamp, saved=null, manual=false) {
        if (manual && submitting) return;
        const run = manual && by('auto').checked;
        clear(false);
        const token = seq;
        picked = file; pickedLibrary = library;
        name.textContent = file.split('/').pop(); name.title = file;
        focus.src = thumb(file,stamp,library); focus.hidden = false;
        text.value = '正在读取…';
        mark();
        try {
            const info = await request('select',{file,library});
            if (token !== seq || removed) return;
            if (saved && saved.check !== info.check) throw Error('图片或 TXT 已更改，请重新点选确认。');
            value = JSON.stringify({file,check:info.check,...(library === 'default' ? {} : {library})});
            text.value = info.text;
            text.scrollTop = 0;
        } catch(err) {
            if (token !== seq || removed) return;
            text.value = err.message;
            text.classList.add('ltg-error');
        }
        if (!saved) changed();
        if (run && value && by('auto').checked && !removed) {
            if (node.graph !== app.graph || node.mode !== 0 || !node.outputs[1]?.links?.length) {
                message('请在主画布启用画廊节点并连接提示词输出，再点击运行。',true);
                return;
            }
            submitting = true;
            root.classList.add('ltg-submitting');
            try {
                const ok = await app.queuePrompt(0, 1);
                if (ok === false) message('提交失败，请检查 ComfyUI 的提示。',true);
            } catch(err) { message(err.message,true); }
            finally { submitting=false;root.classList.remove('ltg-submitting'); }
        }
    }
    function restore(raw) {
        if (raw === value) return;
        clear(false);
        try {
            const item = JSON.parse(raw || '{}');
            if (typeof item.file === 'string' && item.file) {
                void select(item.file, item.library ?? 'default', '', item);
            }
        } catch { message('无法恢复选择，请重新选图。',true); }
    }
    function updatePath() {
        path.value = base + (folder.value ? '\\' + folder.value.replaceAll('/', '\\') : '');
        path.title = path.value;
    }
    async function load(target=1, random=false) {
        const id = ++listSeq;
        const dir = folder.value, mixed = active === MIXED;
        const tagged = paired.checked ? '1' : '0';
        try {
            const data = mixed ? await mixedGroup(entries, tagged) : await request('list', {
                library:active, folder:dir, page:target, tagged, shuffle:random?'1':'0',
            });
            if (id !== listSeq || removed) return;
            if (!pollTimer) message();
            if (mixed) {
                node.properties.localTagView = {paired:paired.checked};
                el('.ltg-count').textContent = fmt(data.total)+' 张  ·  跨库随机';
                if (data.skipped) message(`已跳过 ${data.skipped} 个未就绪的图库，切换到该图库可更新索引。`);
            } else {
                version = data.version; pages = data.pages; current = data.page;
                node.properties.localTagView = {library:active, folder:dir, page:current, paired:paired.checked};
                updatePath();
                page.value = String(current); page.max = String(pages);
                el('.ltg-pages').textContent = '/ ' + fmt(pages) + ' 页';
                el('.ltg-count').textContent = fmt(data.total)+' 张'+(random?'  ·  随机抽取':'  ·  包含子目录');
                by('prev').disabled = current<=1; by('next').disabled = current>=pages;
            }
            const frag = document.createDocumentFragment();
            for (const [file,hasText,library=active,stamp=version,source] of data.items) {
                const b = document.createElement('button');
                b.className = 'ltg-card'; b.dataset.file = file; b.dataset.library = library;
                b.title = source ? `${source}\\${file.replaceAll('/', '\\')}` : file;
                b.setAttribute('aria-label', file.split('/').pop());
                const img = document.createElement('img'); img.loading='lazy'; img.decoding='async'; img.alt='';
                const badge = document.createElement('span'); badge.textContent = hasText?'TXT':'无 TXT';
                if(!hasText) b.classList.add('ltg-missing');
                img.onload = () => b.classList.add('ltg-ready');
                img.onerror = () => {badge.textContent='无法预览'; b.classList.add('ltg-missing');};
                img.src = thumb(file, stamp, library);
                b.append(img,badge); b.onclick=(event)=>select(file,library,stamp,null,event.isTrusted); frag.append(b);
            }
            grid.replaceChildren(frag); mark(); el('.ltg-viewport').scrollTop=0;
            if (!data.total) message(paired.checked ? '暂无符合条件的图片，可以取消「仅带 TXT」。' : '暂无图片，请选择图库并更新索引。');
        } catch(err) { if(id===listSeq) message(err.message,true); }
    }
    function setBusy(busy) {
        for (const control of [folder,paired,page,by('go'),by('prev'),by('next'),by('shuffle')]) control.disabled=busy;
    }
    async function foldersFor(token, view) {
        const data = await request('folders',{library:active});
        if (removed || epoch !== token) return;
        base = data.root; version = data.version;
        const options = data.folders.map(([sub,total]) => new Option((sub || '全部子目录')+'   ·   '+fmt(total),sub));
        folder.replaceChildren(...options);
        const match = options.find(o=>norm(o.value) === norm(view.folder || ''));
        folder.value = match?.value || '';
        folder.title = folder.value || '全部子目录';
        paired.checked = view.paired !== false;
        setBusy(false);
        await load(view.page || 1);
        if (token === epoch && !match && view.folder) message('索引中没有该子目录，已显示整个图库。新增目录后请更新索引。',true);
    }
    async function poll(token, view) {
        if(removed || epoch !== token) return;
        try {
            const state=await request('status',{library:active});
            if(removed || epoch !== token) return;
            if(state.running){
                message(`正在更新当前图库   ·   已扫描 ${fmt(state.count)} 张，可切换到其他图库`);
                pollTimer=setTimeout(()=>poll(token,view),1200); return;
            }
            pollTimer=null; by('refresh').disabled=false;
            if(state.error) throw Error(state.error);
            await foldersFor(token, node.properties.localTagView?.library === active ? node.properties.localTagView : view);
        } catch(err){
            if(token!==epoch) return;
            pollTimer=null;by('refresh').disabled=false;message(err.message,true);
        }
    }
    async function init(view, reset=false) {
        const token=++epoch;
        ++listSeq;
        clearTimeout(pollTimer); pollTimer=null;
        if(reset) clear(false);
        active = view.library ?? 'default';
        grid.replaceChildren(); folder.replaceChildren(); setBusy(true);
        el('.ltg-count').textContent='';el('.ltg-pages').textContent='';
        path.value = path.title = base = ''; by('refresh').disabled=true;
        by('refresh').title = refreshTitle; path.placeholder = pathHint;
        el('.ltg-pager').hidden = folder.hidden = false;
        if(reset){node.properties.localTagView=active === MIXED ? {paired:view.paired} : {...view,library:active};changed();}
        try {
            const data = await request('libraries');
            if(removed || token!==epoch) return;
            entries = data.libraries;
            if (!entries.length) {
                libraries.replaceChildren(new Option('尚未添加图库', ''));
                libraries.disabled = true;
                message('点击「＋ 添加图库」选择图片文件夹，或粘贴完整路径后按回车。');
                return;
            }
            libraries.disabled = false;
            if (active === 'default' && !picked) active = entries[0].id;
            libraries.replaceChildren(...entries.map(item=>new Option(item.root,item.id)));
            libraries.prepend(new Option('全部图库 · 随机', MIXED));
            if (active === MIXED && !entries.some(entry=>entry.ready)) active = entries[0].id;
            if (active === MIXED) {
                libraries.value = MIXED;
                libraries.title = '从全部已建索引的图库随机抽取，选择具体图库可按目录翻页';
                el('.ltg-pager').hidden = folder.hidden = true;
                by('refresh').title = '请先切换到要更新索引的图库';
                path.placeholder = '随机浏览全部子目录，粘贴完整路径可进入指定文件夹';
                paired.checked = view.paired !== false;
                paired.disabled = by('shuffle').disabled = false;
                await load();
                return;
            }
            const entry=entries.find(item=>item.id===active);
            if(!entry){
                libraries.prepend(new Option('请添加原图库',active));libraries.value=active;
                throw Error('找不到原图库，请重新添加该文件夹。');
            }
            libraries.value=active; libraries.title=entry.root;
            path.value=base=entry.root;
            by('refresh').disabled=!!entry.running;
            if(entry.ready) await foldersFor(token,view);
            if(removed || token!==epoch) return;
            if(entry.running) await poll(token,view);
            else if(!entry.ready) message(entry.error || '请点击「更新索引」开始扫描当前图库。',true);
        } catch(err){if(token===epoch) message(err.message,true);}
    }
    const post = (action,query,body={}) => request(action,query,{
        method:'POST',headers:{'X-Local-Gallery':'1','Content-Type':'application/json'},body:JSON.stringify(body),
    });
    async function addLibrary(proposed='') {
        if(by('add').disabled) return;
        by('add').disabled=by('open').disabled=true;
        const token=epoch;
        message('请在 Windows 窗口中选择或确认图库目录。');
        try {
            const entry=await post('add',{}, {path:proposed});
            if(removed || token!==epoch) return;
            if(entry.cancelled){updatePath();message(base ? '' : '点击「＋ 添加图库」选择图片文件夹。');return;}
            await init({library:entry.id,paired:paired.checked},true);
        } catch(err){if(token===epoch) message(err.message,true);}
        finally {by('add').disabled=by('open').disabled=false;}
    }
    function openPath() {
        const raw=path.value.trim().replace(/^"|"$/g,'');
        const q=norm(raw);
        if (!q) {updatePath();return;}
        const match=Array.from(folder.options).find(o=>norm(base+'/'+o.value)===q || norm(o.value)===q);
        if(match){folder.value=match.value;folder.onchange();return;}
        const option=Array.from(libraries.options).filter(o=>o.value && o.value !== MIXED && (q===norm(o.text)||q.startsWith(norm(o.text)+'/')))
            .sort((a,b)=>b.text.length-a.text.length)[0];
        if(option) {
            const sub=raw.replaceAll('\\','/').slice(option.text.length).replace(/^\/+|\/+$/g,'');
            if(option.value===active && sub){message('此子目录不在当前索引中，请更新索引或点击「添加图库」单独添加。',true);return;}
            void init({library:option.value,folder:sub,paired:paired.checked},true);return;
        }
        void addLibrary(raw);
    }
    libraries.onchange=()=>init({library:libraries.value,paired:paired.checked},true);
    by('add').onclick=()=>addLibrary();
    by('refresh').onclick=async()=>{
        const token=epoch;
        by('refresh').disabled=true;
        try{await post('refresh',{library:active});await poll(token,node.properties.localTagView || {});}
        catch(err){if(token===epoch){by('refresh').disabled=false;message(err.message,true);}}
    };
    by('open').onclick=openPath;
    path.onkeydown=e=>{if(e.key==='Enter' && !e.isComposing) openPath();};
    folder.onchange=paired.onchange=()=>{folder.title=folder.value||'全部子目录';grid.replaceChildren();clear();load();};
    by('prev').onclick=()=>load(current-1);
    by('next').onclick=()=>load(current+1);
    by('go').onclick=()=>load(Math.trunc(Number(page.value))||1);
    page.onkeydown=e=>{if(e.key==='Enter')by('go').click();};
    by('shuffle').onclick=()=>load(current,true);
    by('clear').onclick=()=>clear();
    // Move the existing picker into the top layer so canvas zoom and clipping do not apply.
    const dialog = document.createElement('dialog');
    dialog.className = 'ltg-dialog';
    dialog.setAttribute('aria-label', '本地标签画廊');
    const expand = by('expand');
    function movePicker(parent) {
        const viewport = el('.ltg-viewport');
        const ratio = viewport.scrollTop / Math.max(1, viewport.scrollHeight - viewport.clientHeight);
        parent.appendChild(root);
        viewport.scrollTop = ratio * (viewport.scrollHeight - viewport.clientHeight);
        if (picked) grid.querySelector('[aria-pressed="true"]')?.scrollIntoView({block:'nearest'});
    }
    function closePicker() {
        if (!dialog.open) return;
        dialog.close();
        expand.textContent = '放大浏览';
        movePicker(host);
        dialog.remove();
    }
    dialog.oncancel = event => { event.preventDefault(); closePicker(); };
    dialog.onclick = event => { if (event.target === dialog) closePicker(); };
    expand.onclick = () => {
        if (dialog.open) return closePicker();
        document.body.appendChild(dialog);
        dialog.showModal();
        expand.textContent = '返回画布';
        movePicker(dialog);
        expand.focus({preventScroll:true});
    };
    widget = node.addDOMWidget(inputName,'LOCAL_TAG_PICKER',host,{
        serialize:true,hideOnZoom:false,getMinHeight:()=>460,getValue:()=>value,setValue:restore,
    });
    // Ignore stale measurements written back by the ComfyUI DOM renderer on resize.
    Object.defineProperty(widget, 'width', {
        configurable: true, enumerable: true,
        get: () => node.width ?? node.size[0],
        set(_measurement) {},
    });
    widget.serializeValue=()=>value;
    by('auto').checked=false;
    const previous=node.onRemoved;
    node.onRemoved=function(...args){closePicker();by('auto').checked=false;removed=true;clearTimeout(pollTimer);return previous?.apply(this,args);};
    queueMicrotask(()=>{
        const view = node.properties?.localTagView || {};
        if(!removed) init(view.folder ? view : {library:MIXED, paired:view.paired});
    });
    return {widget,minWidth:540,minHeight:520};
}

app.registerExtension({
    name:'LocalTagGallery.Picker',
    getCustomWidgets(){ return { LOCAL_TAG_PICKER: createGallery }; },
    nodeCreated(node){
        if(node.comfyClass!=='LocalTagGallery') return;
        node.setSize([800,860]);
        const resize=node.onResize;
        node.onResize=function(size){size[0]=Math.max(525,size[0]);size[1]=Math.max(545,size[1]);return resize?.call(this,size);};
    },
});

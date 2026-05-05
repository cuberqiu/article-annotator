#!/usr/bin/env python3
"""
Article Annotation Builder
用法：
  python build_article.py --url <article_url> [--output-dir <dir>]
  python build_article.py --html <file.html> --url <original_url> [--output-dir <dir>]
"""

import sys, re, json, hashlib, argparse, unicodedata
from pathlib import Path
from html import escape as html_escape
from urllib.parse import urljoin, urlparse

try:
    from bs4 import BeautifulSoup, Comment, UnicodeDammit
    import requests
except ImportError:
    import subprocess
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install',
                       'beautifulsoup4', 'requests', 'lxml',
                       '--break-system-packages', '-q'], check=True)
    except Exception as e:
        raise SystemExit(
            '缺少依赖 beautifulsoup4 / requests / lxml，且自动安装失败。'
            '请先在当前 Python 环境安装依赖：'
            'python3 -m pip install beautifulsoup4 requests lxml'
        ) from e
    from bs4 import BeautifulSoup, Comment, UnicodeDammit
    import requests

# ─────────────────────────────────────────
#  HTML 模板（带批注功能，完全自包含）
# ─────────────────────────────────────────
HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ARTICLE_TITLE</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#f9f9f7;--surface:#fff;--border:#e5e5e3;
  --text:#1c1c1c;--muted:#8c8c8c;--subtle:#f3f3f1;
  --accent:#2563eb;--accent-bg:#eff6ff;
  --yellow:#fef9c3;--yellow-border:#fbbf24;
  --code-bg:#1e1e2e;--code-text:#cdd6f4;
  --sidebar-width:clamp(320px,28vw,620px);
}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB",sans-serif;
  background:var(--bg);color:var(--text);display:flex;flex-direction:column;height:100vh;overflow:hidden}

/* ─── Toolbar ─── */
.toolbar{background:var(--surface);border-bottom:1px solid var(--border);
  padding:10px 20px;display:flex;align-items:center;gap:10px;flex-shrink:0;z-index:100}
.toolbar-brand{font-weight:700;font-size:14px;color:var(--accent)}
.toolbar-hint{font-size:12px;color:var(--muted);flex:1;text-align:center}
.toolbar-actions{display:flex;align-items:center;gap:10px;margin-left:auto}
.save-help{font-size:12px;color:var(--muted);white-space:nowrap;max-width:260px;overflow:hidden;text-overflow:ellipsis}
.save-help::before{content:"ⓘ ";color:var(--accent);font-weight:700}
.save-status{font-size:12px;color:var(--muted);transition:color .3s}
.save-status.saved{color:#16a34a}
.save-status.saving{color:var(--accent)}

/* ─── Layout ─── */
.layout{display:flex;flex:1;overflow:hidden;position:relative}
.layout.resizing{cursor:col-resize;user-select:none}
.article-area{flex:1 1 auto;min-width:360px;overflow-y:auto;padding:52px clamp(28px,5vw,72px);width:auto}
.article-area>.art-header,.article-area>#article-content{max-width:820px;margin-left:auto;margin-right:auto}
.sidebar-resizer{flex:0 0 12px;width:12px;cursor:col-resize;position:relative;background:#fafafa;border-left:1px solid var(--border);border-right:1px solid var(--border)}
.sidebar-resizer::after{content:"";position:absolute;top:50%;left:50%;width:3px;height:56px;border-radius:999px;background:#cfcfcd;transform:translate(-50%,-50%);opacity:.65}
.sidebar-resizer:hover::after,.layout.resizing .sidebar-resizer::after{background:var(--accent);opacity:1}
.sidebar{width:var(--sidebar-width);min-width:260px;max-width:min(720px,60vw);background:var(--surface);
  display:flex;flex-direction:column;overflow:hidden}
.sidebar-head{padding:14px 16px 12px;border-bottom:1px solid var(--border);
  display:flex;align-items:center;justify-content:space-between;flex-shrink:0}
.sidebar-head h3{font-size:12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.6px}
.ann-count{background:var(--subtle);border-radius:10px;padding:2px 8px;font-size:12px;color:var(--muted)}
.sidebar-body{flex:1;overflow:hidden;padding:0 10px;position:relative}
.sidebar-footer{padding:10px 12px;border-top:1px solid var(--border);flex-shrink:0}
.ann-connectors{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:30;overflow:visible}
.ann-connectors path{fill:none;stroke-width:2;stroke-linecap:round;stroke-dasharray:7 7;opacity:.72}

/* ─── Article Header ─── */
.art-header{margin-bottom:40px;padding-bottom:28px;border-bottom:2px solid var(--border)}
.art-title{font-size:28px;font-weight:700;line-height:1.35;margin-bottom:14px}
.art-meta{font-size:13px;color:var(--muted);display:flex;gap:14px;flex-wrap:wrap;align-items:center}
.art-meta a{color:var(--accent);text-decoration:none}
.art-meta a:hover{text-decoration:underline}

/* ─── Article Content ─── */
#article-content h1,#article-content h2,#article-content h3,
#article-content h4,#article-content h5,#article-content h6{
  font-weight:700;line-height:1.35;margin:32px 0 12px}
#article-content h1{font-size:24px}
#article-content h2{font-size:20px}
#article-content h3{font-size:17px}
#article-content h4{font-size:15px}
#article-content p{font-size:16.5px;line-height:1.85;margin-bottom:18px;color:var(--text)}
#article-content ul,#article-content ol{padding-left:24px;margin-bottom:18px}
#article-content li{font-size:16px;line-height:1.8;margin-bottom:4px}
#article-content blockquote{
  border-left:3px solid var(--yellow-border);background:var(--yellow);
  padding:12px 18px;margin:20px 0;border-radius:0 6px 6px 0;font-style:italic}
#article-content img{max-width:100%;height:auto;border-radius:6px;margin:16px 0;display:block}
#article-content img{cursor:pointer}
#article-content figure{margin:20px 0;text-align:center}
#article-content figcaption{font-size:13px;color:var(--muted);margin-top:8px;font-style:italic}
#article-content table{width:100%;border-collapse:collapse;margin:20px 0;font-size:14px;cursor:pointer}
#article-content th,#article-content td{border:1px solid var(--border);padding:8px 12px;text-align:left}
#article-content th{background:var(--subtle);font-weight:600}
#article-content .ann-table-wrap>table{margin:0}
#article-content iframe{width:100%;aspect-ratio:16/9;border:none;border-radius:8px;margin:16px 0}
#article-content hr{border:none;border-top:1px solid var(--border);margin:28px 0}

/* ─── Code Blocks ─── */
#article-content pre{
  background:var(--code-bg);color:var(--code-text);
  padding:20px;border-radius:8px;overflow-x:auto;
  margin:20px 0;font-family:"JetBrains Mono","Fira Code","Cascadia Code",Menlo,monospace;
  font-size:13.5px;line-height:1.65;position:relative}
#article-content pre .copy-btn{
  position:absolute;top:10px;right:10px;background:rgba(255,255,255,.15);
  color:#cdd6f4;border:none;border-radius:5px;padding:4px 10px;font-size:11px;
  cursor:pointer;opacity:0;transition:opacity .2s}
#article-content pre:hover .copy-btn{opacity:1}
#article-content pre .copy-btn:hover{background:rgba(255,255,255,.25)}
#article-content code:not(pre code){
  background:#f0f0f0;color:#d63384;padding:2px 6px;border-radius:4px;
  font-family:"JetBrains Mono","Fira Code",Menlo,monospace;font-size:.9em}

/* ─── Annotation Highlights ─── */
.ann-highlight{
  --ann-bg:#fef3a7;--ann-hover:#fde68a;--ann-strong:#d97706;
  --ann-border:#f59e0b;--ann-glow:rgba(245,158,11,.18);
  background:var(--ann-bg);border-radius:3px;cursor:pointer;
  border-bottom:2px solid var(--ann-border);padding:1px 2px;
  box-shadow:0 0 0 1px var(--ann-glow);
  transition:background .15s,box-shadow .15s}
.ann-highlight[data-color="red"]{--ann-bg:#fecaca;--ann-hover:#fca5a5;--ann-strong:#dc2626;--ann-border:#ef4444;--ann-glow:rgba(239,68,68,.22)}
.ann-highlight[data-color="green"]{--ann-bg:#bbf7d0;--ann-hover:#86efac;--ann-strong:#16a34a;--ann-border:#22c55e;--ann-glow:rgba(34,197,94,.22)}
.ann-highlight:hover{background:var(--ann-hover)}
.ann-highlight.ann-preview{
  background:var(--ann-hover);box-shadow:0 0 0 2px var(--ann-border),0 0 0 5px var(--ann-glow)}
.ann-highlight.ann-active{
  background:var(--ann-hover);box-shadow:0 0 0 2px var(--ann-strong),0 0 0 5px var(--ann-glow)}
.ann-highlight[data-num]::after{
  content:attr(data-num);display:inline-flex;align-items:center;justify-content:center;
  min-width:16px;height:16px;margin-left:4px;padding:0 4px;border-radius:999px;
  background:var(--ann-strong);color:#fff;font-size:10px;font-weight:700;line-height:16px;
  vertical-align:2px;text-decoration:none}
.ann-image-wrap{
  --ann-bg:#fef3a7;--ann-hover:#fde68a;--ann-strong:#d97706;
  --ann-border:#f59e0b;--ann-glow:rgba(245,158,11,.18);
  position:relative;display:block;width:fit-content;max-width:100%;margin:16px 0;
  border-radius:8px;line-height:0;cursor:pointer;outline:3px solid var(--ann-border);
  box-shadow:0 0 0 6px var(--ann-glow);transition:box-shadow .15s,outline-color .15s}
#article-content figure .ann-image-wrap{margin:16px auto}
.ann-image-wrap[data-color="red"]{--ann-bg:#fecaca;--ann-hover:#fca5a5;--ann-strong:#dc2626;--ann-border:#ef4444;--ann-glow:rgba(239,68,68,.22)}
.ann-image-wrap[data-color="green"]{--ann-bg:#bbf7d0;--ann-hover:#86efac;--ann-strong:#16a34a;--ann-border:#22c55e;--ann-glow:rgba(34,197,94,.22)}
.ann-image-wrap.ann-preview,.ann-image-wrap.ann-active{outline-color:var(--ann-strong);box-shadow:0 0 0 7px var(--ann-glow),0 0 0 2px var(--ann-strong)}
.ann-image-wrap>img,.ann-image-wrap>picture{display:block;max-width:100%;margin:0!important}
.ann-image-wrap img{margin:0!important}
.ann-image-badge{
  position:absolute;right:8px;top:8px;display:inline-flex;align-items:center;justify-content:center;
  min-width:20px;height:20px;padding:0 7px;border-radius:999px;background:var(--ann-strong);
  color:#fff;font-size:11px;font-weight:700;line-height:20px;z-index:2;box-shadow:0 1px 4px rgba(0,0,0,.18)}
.ann-table-wrap{
  --ann-bg:#fef3a7;--ann-hover:#fde68a;--ann-strong:#d97706;
  --ann-border:#f59e0b;--ann-glow:rgba(245,158,11,.18);
  position:relative;display:block;width:100%;max-width:100%;margin:20px 0;border-radius:8px;
  cursor:pointer;outline:3px solid var(--ann-border);box-shadow:0 0 0 6px var(--ann-glow);
  transition:box-shadow .15s,outline-color .15s}
.ann-table-wrap[data-color="red"]{--ann-bg:#fecaca;--ann-hover:#fca5a5;--ann-strong:#dc2626;--ann-border:#ef4444;--ann-glow:rgba(239,68,68,.22)}
.ann-table-wrap[data-color="green"]{--ann-bg:#bbf7d0;--ann-hover:#86efac;--ann-strong:#16a34a;--ann-border:#22c55e;--ann-glow:rgba(34,197,94,.22)}
.ann-table-wrap.ann-preview,.ann-table-wrap.ann-active{outline-color:var(--ann-strong);box-shadow:0 0 0 7px var(--ann-glow),0 0 0 2px var(--ann-strong)}
.ann-table-badge{
  position:absolute;right:8px;top:8px;display:inline-flex;align-items:center;justify-content:center;
  min-width:20px;height:20px;padding:0 7px;border-radius:999px;background:var(--ann-strong);
  color:#fff;font-size:11px;font-weight:700;line-height:20px;z-index:2;box-shadow:0 1px 4px rgba(0,0,0,.18)}

/* ─── Selection Popup ─── */
.ann-popup{
  position:fixed;z-index:500;background:#fff;border:1px solid var(--border);
  border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.12);
  padding:14px;width:300px;display:none}
.ann-popup.open{display:block}
.ann-popup-label{font-size:12px;color:var(--muted);margin-bottom:8px}
.ann-popup textarea{
  width:100%;min-height:80px;border:1px solid var(--border);border-radius:7px;
  padding:9px;font-size:13.5px;font-family:inherit;resize:vertical;
  outline:none;line-height:1.6;color:var(--text)}
.ann-popup textarea:focus{border-color:var(--accent)}
.ann-color-row{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:8px 0 10px}
.ann-color-label{font-size:12px;color:var(--muted)}
.ann-swatches{display:flex;gap:8px;align-items:center}
.ann-swatch{width:24px;height:24px;border-radius:999px;border:2px solid transparent;cursor:pointer;box-shadow:inset 0 0 0 1px rgba(0,0,0,.12)}
.ann-swatch[data-color="yellow"]{background:#fbbf24}
.ann-swatch[data-color="green"]{background:#22c55e}
.ann-swatch[data-color="red"]{background:#ef4444}
.ann-swatch.active{border-color:#111;box-shadow:0 0 0 2px #fff,0 0 0 4px rgba(0,0,0,.18)}
.ann-popup-actions{display:flex;gap:8px;margin-top:9px;justify-content:flex-end}

/* ─── Buttons ─── */
.btn{padding:7px 14px;border-radius:7px;font-size:13px;font-family:inherit;
  cursor:pointer;border:none;font-weight:500;transition:opacity .15s}
.btn:hover{opacity:.85}
.btn-primary{background:var(--accent);color:#fff}
.btn-ghost{background:var(--subtle);color:#555}
.btn-danger{background:#fff;color:#dc2626;border:1px solid #fecaca}
.btn-save{background:#f97316;color:#fff;box-shadow:0 2px 10px rgba(249,115,22,.25);font-weight:700}
.btn-save:hover{opacity:1;background:#ea580c}
.btn-full{width:100%;padding:9px;font-size:13px;margin-bottom:6px}
.btn-sm{padding:4px 10px;font-size:11.5px;border-radius:5px}

/* ─── Annotation Cards ─── */
.ann-empty{text-align:center;color:#ccc;font-size:13px;padding:40px 10px;line-height:2}
.ann-rail{position:relative;height:100%;min-height:100%}
.ann-card{
  --ann-card-bg:#fff7bd;--ann-card-border:#fbbf24;--ann-card-strong:#d97706;
  --ann-card-shadow:rgba(217,119,6,.18);--ann-card-text:#856404;
  position:absolute;left:0;right:0;
  background:var(--ann-card-bg);border:1px solid var(--ann-card-border);border-left:4px solid var(--ann-card-strong);border-radius:8px;
  padding:12px;margin-bottom:0;cursor:pointer;transition:box-shadow .15s,transform .15s}
.ann-card[data-color="red"]{--ann-card-bg:#fee2e2;--ann-card-border:#f87171;--ann-card-strong:#dc2626;--ann-card-shadow:rgba(220,38,38,.18);--ann-card-text:#991b1b}
.ann-card[data-color="green"]{--ann-card-bg:#dcfce7;--ann-card-border:#4ade80;--ann-card-strong:#16a34a;--ann-card-shadow:rgba(22,163,74,.18);--ann-card-text:#166534}
.ann-card:hover{box-shadow:0 3px 12px var(--ann-card-shadow);transform:translateY(-1px)}
.ann-card.editing{cursor:default}
.ann-card.editing:hover{transform:none}
.ann-card.active{border-color:var(--ann-card-strong);box-shadow:0 0 0 2px var(--ann-card-shadow),0 4px 14px var(--ann-card-shadow)}
.card-num{display:inline-block;background:var(--ann-card-strong);color:#fff;
  font-size:11px;font-weight:700;border-radius:999px;padding:2px 8px;margin-bottom:8px}
.card-quote{font-size:12px;color:var(--ann-card-text);font-style:italic;line-height:1.55;margin-bottom:8px;
  background:rgba(255,255,255,.55);border-left:3px solid var(--ann-card-strong);border-radius:4px;
  padding:7px 9px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical}
.card-note{font-size:13px;color:#333;line-height:1.6;white-space:pre-wrap}
.card-editor{margin-top:2px}
.card-note-input{
  width:100%;min-height:86px;border:1px solid var(--ann-card-border);border-radius:6px;
  background:rgba(255,255,255,.78);color:#222;font:inherit;font-size:13px;line-height:1.55;
  padding:8px 9px;resize:vertical;outline:none}
.card-note-input:focus{border-color:var(--ann-card-strong);box-shadow:0 0 0 2px var(--ann-card-shadow)}
.card-actions{display:flex;gap:6px;margin-top:8px;align-items:center;flex-wrap:wrap}
.card-actions .ann-swatches{margin-left:auto}
.card-actions .ann-swatch{width:18px;height:18px}

/* ─── Auth Banner ─── */
.auth-banner{
  background:var(--accent-bg);border-bottom:1px solid #bfdbfe;
  padding:9px 20px;display:flex;align-items:center;gap:12px;flex-shrink:0;font-size:13px}
.auth-banner.hidden{display:none}

@media (max-width: 860px) {
  body{height:auto;min-height:100vh;overflow:auto}
  .toolbar{flex-wrap:wrap;padding:10px 14px}
  .toolbar-hint{order:3;flex-basis:100%;text-align:left}
  .toolbar-actions{margin-left:0}
  .layout{flex-direction:column;overflow:visible}
  .article-area{min-width:0;max-width:none;padding:30px 20px}
  .article-area>.art-header,.article-area>#article-content{max-width:none}
  .sidebar-resizer{display:none}
  .ann-connectors{display:none}
  .sidebar{width:100%;min-width:0;max-height:48vh;border-left:none;border-top:1px solid var(--border)}
  .sidebar-body{overflow-y:auto;padding:10px}
  .ann-rail{height:auto;min-height:0}
  .ann-card{position:relative;left:auto;right:auto;top:auto!important;margin-bottom:10px}
  .ann-popup{width:min(300px, calc(100vw - 24px))}
}
</style>
</head>
<body>

<!-- Auth banner (shown until File System Access is granted) -->
<div class="auth-banner" id="auth-banner">
  <span>💾 首次保存需要选择当前 index.html 授权写入，之后批注会保存到当前文件（仅支持 Chrome / Edge）</span>
  <button class="btn btn-primary" style="padding:5px 12px;font-size:12px" onclick="requestSaveAccess()">选择当前文件</button>
  <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" onclick="dismissBanner()">稍后再说</button>
</div>

<!-- Toolbar -->
<div class="toolbar">
  <span class="toolbar-brand">✏️ 文章批注</span>
  <span class="toolbar-hint">选中任意文字 → 添加批注</span>
  <div class="toolbar-actions">
    <span class="save-help" title="浏览器安全限制：网页不能直接写入本地磁盘，首次保存需要选择当前 index.html 授权，之后才能写回。">首次需选当前文件授权（浏览器安全限制）</span>
    <span class="save-status" id="save-status"></span>
    <button class="btn btn-save" onclick="saveCurrentFile()">💾 保存到当前 HTML</button>
  </div>
</div>

<!-- Main layout -->
<div class="layout">

  <!-- Article -->
  <div class="article-area">
    <div class="art-header">
      <div class="art-title">ARTICLE_TITLE</div>
      <div class="art-meta">
        ARTICLE_META
      </div>
    </div>
    <div id="article-content">
ARTICLE_BODY
    </div>
  </div>

  <div class="sidebar-resizer" id="sidebar-resizer" title="拖动调整批注栏宽度"></div>

  <!-- Sidebar -->
  <div class="sidebar">
    <div class="sidebar-head">
      <h3>我的批注</h3>
      <span class="ann-count" id="ann-count">0</span>
    </div>
    <div class="sidebar-body" id="ann-list">
      <div class="ann-empty">还没有批注<br>选中文字开始记录</div>
    </div>
  </div>

  <svg class="ann-connectors" id="ann-connectors" aria-hidden="true"></svg>

</div>

<!-- Selection Popup -->
<div class="ann-popup" id="ann-popup">
  <div class="ann-popup-label">为选中的文字添加批注</div>
  <div class="ann-color-row">
    <span class="ann-color-label">重要性</span>
    <div class="ann-swatches">
      <button type="button" class="ann-swatch active" data-color="yellow" title="黄色" aria-label="黄色" onclick="selectAnnotationColor('yellow')"></button>
      <button type="button" class="ann-swatch" data-color="green" title="绿色" aria-label="绿色" onclick="selectAnnotationColor('green')"></button>
      <button type="button" class="ann-swatch" data-color="red" title="红色" aria-label="红色" onclick="selectAnnotationColor('red')"></button>
    </div>
  </div>
  <textarea id="popup-ta" placeholder="写下你的疑问或想法…"></textarea>
  <div class="ann-popup-actions">
    <button class="btn btn-ghost" onclick="closePopup()">取消</button>
    <button class="btn btn-primary" onclick="saveAnnotation()">保存批注</button>
  </div>
</div>

<!-- Saved annotation data -->
<script id="__annotations__" type="application/json">SAVED_ANNOTATIONS</script>

<script>
// ═══════════════════════════════════════════
//  State
// ═══════════════════════════════════════════
let annotations = {};   // id -> { id, type, selectedText, note, color, range/imageIndex/tableIndex, timestamp }
let pendingText  = '';   // text currently selected, waiting for note
let pendingRange = null; // cloned browser Range for the current selection
let pendingRangeInfo = null; // text offsets used to restore highlights after save
let pendingAnnotationType = 'text';
let pendingImageIndex = null;
let pendingImageEl = null;
let pendingTableIndex = null;
let pendingTableEl = null;
let previewId = null;    // temporary highlight while the note editor is open
let pendingColor = 'yellow';
let editingAnnotationId = null;
let fileHandle   = null; // File System Access API handle
const storageKey = 'article-annotator:' + location.pathname;
const sidebarWidthKey = storageKey + ':sidebarWidth';
const fileHandleDbName = 'article-annotator-file-handles';
const fileHandleStoreName = 'handles';
const fileHandleKey = storageKey + ':fileHandle';

// Restore saved annotations
try {
  const raw = document.getElementById('__annotations__').textContent.trim();
  if (raw && raw !== 'null') annotations = JSON.parse(raw);
} catch(e) {}
if (!Object.keys(annotations).length) {
  try {
    annotations = JSON.parse(localStorage.getItem(storageKey) || '{}') || {};
  } catch(e) {}
}

function persistLocalBackup() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(annotations));
  } catch(e) {}
}

function normalizeColor(color) {
  return ['yellow', 'green', 'red'].includes(color) ? color : 'yellow';
}

function annotationColor(id) {
  return normalizeColor(annotations[id]?.color);
}

function selectAnnotationColor(color) {
  pendingColor = normalizeColor(color);
  document.querySelectorAll('#ann-popup .ann-swatch').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.color === pendingColor);
  });
  if (previewId) {
    document.querySelectorAll(`.ann-highlight[data-id="${previewId}"]`).forEach(mark => {
      mark.dataset.color = pendingColor;
    });
    document.querySelectorAll(`.ann-image-wrap[data-id="${previewId}"]`).forEach(wrapper => {
      wrapper.dataset.color = pendingColor;
    });
    document.querySelectorAll(`.ann-table-wrap[data-id="${previewId}"]`).forEach(wrapper => {
      wrapper.dataset.color = pendingColor;
    });
  }
}

function clampSidebarWidth(width) {
  const min = 260;
  const max = Math.max(300, Math.min(window.innerWidth * 0.65, window.innerWidth - 480));
  return Math.round(Math.min(Math.max(width, min), max));
}

function applySidebarWidth(width) {
  const next = clampSidebarWidth(width);
  document.documentElement.style.setProperty('--sidebar-width', next + 'px');
  requestAnimationFrame(positionAnnotationCards);
  return next;
}

function restoreSidebarWidth() {
  const saved = parseInt(localStorage.getItem(sidebarWidthKey) || '', 10);
  if (Number.isFinite(saved)) applySidebarWidth(saved);
}

function initSidebarResize() {
  const resizer = document.getElementById('sidebar-resizer');
  const layout = document.querySelector('.layout');
  if (!resizer || !layout) return;

  let dragging = false;
  resizer.addEventListener('pointerdown', (e) => {
    dragging = true;
    layout.classList.add('resizing');
    resizer.setPointerCapture?.(e.pointerId);
    e.preventDefault();
  });

  resizer.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const width = applySidebarWidth(window.innerWidth - e.clientX);
    localStorage.setItem(sidebarWidthKey, String(width));
  });

  const stop = () => {
    if (!dragging) return;
    dragging = false;
    layout.classList.remove('resizing');
    requestAnimationFrame(positionAnnotationCards);
  };
  resizer.addEventListener('pointerup', stop);
  resizer.addEventListener('pointercancel', stop);
}

// ═══════════════════════════════════════════
//  Selection → Popup
// ═══════════════════════════════════════════
document.addEventListener('mouseup', (e) => {
  if (e.target.closest('#ann-popup') || e.target.closest('.sidebar')) return;
  if (e.target.closest('#article-content img, #article-content .ann-image-wrap')) return;
  const tableTarget = e.target.closest('#article-content table, #article-content .ann-table-wrap');
  setTimeout(() => {
    const sel  = window.getSelection();
    const text = sel ? sel.toString().trim() : '';
    if (text.length < 2) {
      if (tableTarget) return;
      closePopup();
      return;
    }

    // Only allow selections within article content
    const range = sel.getRangeAt(0);
    if (!document.getElementById('article-content').contains(range.commonAncestorContainer)) {
      closePopup(); return;
    }

    // Position popup near selection
    const rect   = range.getBoundingClientRect();
    const popup  = document.getElementById('ann-popup');
    const scrollY = window.scrollY || document.documentElement.scrollTop;
    const scrollX = window.scrollX || document.documentElement.scrollLeft;

    let top  = rect.bottom + scrollY + 10;
    let left = rect.left  + scrollX;

    // Keep popup within viewport
    const pw = 300;
    if (left + pw > window.innerWidth - 20) left = window.innerWidth - pw - 20;
    if (left < 10) left = 10;

    popup.style.top  = top  + 'px';
    popup.style.left = left + 'px';
    popup.classList.add('open');
    pendingText = text;
    pendingRange = range.cloneRange();
    pendingRangeInfo = captureRange(range);
    selectAnnotationColor('yellow');
    showSelectionPreview(range.cloneRange());

    const ta = document.getElementById('popup-ta');
    ta.value = '';
    ta.focus();
  }, 20);
});

document.getElementById('article-content')?.addEventListener('click', (e) => {
  if (e.target.closest('.ann-highlight')) return;
  if (e.target.closest('a, button, input, textarea, select')) return;

  const wrap = e.target.closest('.ann-image-wrap');
  const img = e.target.closest('img') || wrap?.querySelector('img');
  const content = document.getElementById('article-content');

  if (img && content.contains(img)) {
    e.preventDefault();
    e.stopPropagation();
    const existingId = existingImageAnnotationId(img);
    if (existingId) {
      jumpToCard(existingId);
      return;
    }
    openImageAnnotationPopup(img);
    return;
  }

  const tableWrap = e.target.closest('.ann-table-wrap');
  const table = e.target.closest('table') || tableWrap?.querySelector('table');
  if (!table || !content.contains(table)) return;
  if ((window.getSelection()?.toString().trim() || '').length > 1) return;

  e.preventDefault();
  e.stopPropagation();
  const existingTableId = existingTableAnnotationId(table);
  if (existingTableId) {
    jumpToCard(existingTableId);
    return;
  }
  openTableAnnotationPopup(table);
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePopup();
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
    if (document.getElementById('ann-popup').classList.contains('open')) saveAnnotation();
  }
});

function closePopup(keepPreview = false) {
  document.getElementById('ann-popup').classList.remove('open');
  window.getSelection()?.removeAllRanges();
  if (!keepPreview) clearPreviewHighlight();
  pendingText = '';
  pendingRange = null;
  pendingRangeInfo = null;
  pendingAnnotationType = 'text';
  pendingImageIndex = null;
  pendingImageEl = null;
  pendingTableIndex = null;
  pendingTableEl = null;
  pendingColor = 'yellow';
  document.getElementById('popup-ta').placeholder = '写下你的疑问或想法…';
}

function positionPopupNearRect(rect) {
  const popup = document.getElementById('ann-popup');
  const scrollY = window.scrollY || document.documentElement.scrollTop;
  const scrollX = window.scrollX || document.documentElement.scrollLeft;
  let top = rect.bottom + scrollY + 10;
  let left = rect.left + scrollX;
  const pw = 300;
  if (left + pw > window.innerWidth - 20) left = window.innerWidth - pw - 20;
  if (left < 10) left = 10;
  if (top + 220 > window.innerHeight && rect.top > 240) top = rect.top + scrollY - 220;
  popup.style.top = top + 'px';
  popup.style.left = left + 'px';
  popup.classList.add('open');
}

function articleImages() {
  return Array.from(document.querySelectorAll('#article-content img'));
}

function imageIndexFor(img) {
  return articleImages().indexOf(img);
}

function imageByIndex(index) {
  return articleImages()[index] || null;
}

function imageAnnotationLabel(img, index) {
  const alt = (img.getAttribute('alt') || '').trim();
  const caption = (img.closest('figure')?.querySelector('figcaption')?.innerText || '').trim();
  const src = (img.getAttribute('src') || '').split('/').pop() || '';
  const detail = alt || caption || src;
  return detail ? `图片 ${index + 1}: ${detail}` : `图片 ${index + 1}`;
}

function existingImageAnnotationId(img) {
  const wrapperId = img.closest('.ann-image-wrap')?.dataset.id;
  if (wrapperId && annotations[wrapperId]?.type === 'image') return wrapperId;
  const index = imageIndexFor(img);
  return Object.keys(annotations).find(id =>
    annotations[id]?.type === 'image' && annotations[id]?.imageIndex === index);
}

function openImageAnnotationPopup(img) {
  closePopup();
  const index = imageIndexFor(img);
  if (index < 0) return;

  pendingAnnotationType = 'image';
  pendingImageIndex = index;
  pendingImageEl = img;
  pendingText = imageAnnotationLabel(img, index);
  pendingRange = null;
  pendingRangeInfo = null;
  selectAnnotationColor('yellow');
  showImagePreview(img);
  positionPopupNearRect((img.closest('.ann-image-wrap') || img).getBoundingClientRect());

  const ta = document.getElementById('popup-ta');
  ta.placeholder = '给这张图片写备注…';
  ta.value = '';
  ta.focus();
}

function articleTables() {
  return Array.from(document.querySelectorAll('#article-content table'));
}

function tableIndexFor(table) {
  return articleTables().indexOf(table);
}

function tableByIndex(index) {
  return articleTables()[index] || null;
}

function tableAnnotationLabel(table, index) {
  const caption = (table.closest('figure')?.querySelector('figcaption')?.innerText || table.querySelector('caption')?.innerText || '').trim();
  const firstRow = Array.from(table.querySelectorAll('tr:first-child th, tr:first-child td'))
    .map(cell => cell.innerText.trim())
    .filter(Boolean)
    .join(' / ');
  const detail = caption || firstRow || table.innerText.trim().replace(/\s+/g, ' ').slice(0, 80);
  return detail ? `表格 ${index + 1}: ${detail}` : `表格 ${index + 1}`;
}

function existingTableAnnotationId(table) {
  const wrapperId = table.closest('.ann-table-wrap')?.dataset.id;
  if (wrapperId && annotations[wrapperId]?.type === 'table') return wrapperId;
  const index = tableIndexFor(table);
  return Object.keys(annotations).find(id =>
    annotations[id]?.type === 'table' && annotations[id]?.tableIndex === index);
}

function openTableAnnotationPopup(table) {
  closePopup();
  const index = tableIndexFor(table);
  if (index < 0) return;

  pendingAnnotationType = 'table';
  pendingTableIndex = index;
  pendingTableEl = table;
  pendingText = tableAnnotationLabel(table, index);
  pendingRange = null;
  pendingRangeInfo = null;
  selectAnnotationColor('yellow');
  showTablePreview(table);
  positionPopupNearRect((table.closest('.ann-table-wrap') || table).getBoundingClientRect());

  const ta = document.getElementById('popup-ta');
  ta.placeholder = '给这个表格写备注…';
  ta.value = '';
  ta.focus();
}

function sortedAnnotationIds() {
  return Object.keys(annotations).sort((a, b) => {
    const an = annotationPrimaryElement(a);
    const bn = annotationPrimaryElement(b);
    if (an && bn && an !== bn) {
      const pos = an.compareDocumentPosition(bn);
      if (pos & Node.DOCUMENT_POSITION_FOLLOWING) return -1;
      if (pos & Node.DOCUMENT_POSITION_PRECEDING) return 1;
    }
    const ax = annotations[a]?.range?.start ?? Number.MAX_SAFE_INTEGER;
    const bx = annotations[b]?.range?.start ?? Number.MAX_SAFE_INTEGER;
    if (ax !== bx) return ax - bx;
    const ai = annotations[a]?.imageIndex ?? annotations[a]?.tableIndex ?? Number.MAX_SAFE_INTEGER;
    const bi = annotations[b]?.imageIndex ?? annotations[b]?.tableIndex ?? Number.MAX_SAFE_INTEGER;
    if (ai !== bi) return ai - bi;
    return (annotations[a]?.timestamp || '').localeCompare(annotations[b]?.timestamp || '');
  });
}

function annotationPrimaryElement(id) {
  const a = annotations[id];
  if (a?.type === 'image') return imageByIndex(a.imageIndex)?.closest('.ann-image-wrap') || imageByIndex(a.imageIndex);
  if (a?.type === 'table') return tableByIndex(a.tableIndex)?.closest('.ann-table-wrap') || tableByIndex(a.tableIndex);
  return document.querySelector(`.ann-highlight[data-id="${id}"]`);
}

function textNodesInArticle() {
  const content = document.getElementById('article-content');
  const nodes = [];
  const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT);
  let node;
  while (node = walker.nextNode()) nodes.push(node);
  return nodes;
}

function textNodeSpans() {
  let pos = 0;
  return textNodesInArticle().map(node => {
    const span = { node, start: pos, end: pos + node.nodeValue.length };
    pos = span.end;
    return span;
  });
}

function boundaryOffset(container, offset) {
  const content = document.getElementById('article-content');
  try {
    const probe = document.createRange();
    probe.setStart(content, 0);
    probe.setEnd(container, offset);
    return probe.toString().length;
  } catch(e) {
    let total = 0;
    for (const node of textNodesInArticle()) {
      if (container === node) return total + offset;
      total += node.nodeValue.length;
    }
    return total;
  }
}

function captureRange(range) {
  const start = boundaryOffset(range.startContainer, range.startOffset);
  const end = boundaryOffset(range.endContainer, range.endOffset);
  return { start: Math.min(start, end), end: Math.max(start, end) };
}

function rangeFromTextOffsets(info) {
  if (!info || typeof info.start !== 'number' || typeof info.end !== 'number') return null;
  const start = Math.min(info.start, info.end);
  const end = Math.max(info.start, info.end);
  if (end <= start) return null;

  let total = 0;
  let startNode = null, endNode = null, startOffset = 0, endOffset = 0;
  for (const node of textNodesInArticle()) {
    const next = total + node.nodeValue.length;
    if (!startNode && start >= total && start <= next) {
      startNode = node;
      startOffset = Math.min(node.nodeValue.length, Math.max(0, start - total));
    }
    if (!endNode && end >= total && end <= next) {
      endNode = node;
      endOffset = Math.min(node.nodeValue.length, Math.max(0, end - total));
      break;
    }
    total = next;
  }

  if (!startNode || !endNode) return null;
  const range = document.createRange();
  range.setStart(startNode, startOffset);
  range.setEnd(endNode, endOffset);
  return range;
}

function imageVisualNode(img) {
  return img.closest('picture') || img;
}

function ensureImageWrapper(img) {
  const existing = img.closest('.ann-image-wrap');
  if (existing) return existing;
  const visual = imageVisualNode(img);
  const wrapper = document.createElement('span');
  wrapper.className = 'ann-image-wrap';
  visual.parentNode.insertBefore(wrapper, visual);
  wrapper.appendChild(visual);
  return wrapper;
}

function imageBadge(wrapper) {
  let badge = Array.from(wrapper.children).find(el => el.classList?.contains('ann-image-badge'));
  if (!badge) {
    badge = document.createElement('span');
    badge.className = 'ann-image-badge';
    wrapper.appendChild(badge);
  }
  return badge;
}

function applyImageAnnotation(id, num = '') {
  const a = annotations[id];
  if (!a || a.type !== 'image') return false;
  const img = imageByIndex(a.imageIndex);
  if (!img) return false;
  const wrapper = ensureImageWrapper(img);
  wrapper.dataset.id = id;
  wrapper.dataset.color = annotationColor(id);
  wrapper.classList.remove('ann-preview');
  wrapper.title = a.note || '';
  imageBadge(wrapper).textContent = num ? String(num) : '';
  return true;
}

function ensureTableWrapper(table) {
  const existing = table.closest('.ann-table-wrap');
  if (existing) return existing;
  const wrapper = document.createElement('div');
  wrapper.className = 'ann-table-wrap';
  table.parentNode.insertBefore(wrapper, table);
  wrapper.appendChild(table);
  return wrapper;
}

function tableBadge(wrapper) {
  let badge = Array.from(wrapper.children).find(el => el.classList?.contains('ann-table-badge'));
  if (!badge) {
    badge = document.createElement('span');
    badge.className = 'ann-table-badge';
    wrapper.appendChild(badge);
  }
  return badge;
}

function applyTableAnnotation(id, num = '') {
  const a = annotations[id];
  if (!a || a.type !== 'table') return false;
  const table = tableByIndex(a.tableIndex);
  if (!table) return false;
  const wrapper = ensureTableWrapper(table);
  wrapper.dataset.id = id;
  wrapper.dataset.color = annotationColor(id);
  wrapper.classList.remove('ann-preview');
  wrapper.title = a.note || '';
  tableBadge(wrapper).textContent = num ? String(num) : '';
  return true;
}

function removeTableAnnotation(annId) {
  document.querySelectorAll(`.ann-table-wrap[data-id="${annId}"]`).forEach(wrapper => {
    Array.from(wrapper.childNodes).forEach(child => {
      if (child.nodeType === 1 && child.classList.contains('ann-table-badge')) return;
      wrapper.parentNode.insertBefore(child, wrapper);
    });
    wrapper.remove();
  });
}

function removeImageAnnotation(annId) {
  document.querySelectorAll(`.ann-image-wrap[data-id="${annId}"]`).forEach(wrapper => {
    Array.from(wrapper.childNodes).forEach(child => {
      if (child.nodeType === 1 && child.classList.contains('ann-image-badge')) return;
      wrapper.parentNode.insertBefore(child, wrapper);
    });
    wrapper.remove();
  });
}

function showImagePreview(img) {
  clearPreviewHighlight();
  previewId = '__preview_' + Date.now().toString(36);
  const wrapper = ensureImageWrapper(img);
  wrapper.dataset.id = previewId;
  wrapper.dataset.color = pendingColor;
  wrapper.classList.add('ann-preview');
  wrapper.title = '正在添加图片批注';
  imageBadge(wrapper).textContent = '+';
}

function showTablePreview(table) {
  clearPreviewHighlight();
  previewId = '__preview_' + Date.now().toString(36);
  const wrapper = ensureTableWrapper(table);
  wrapper.dataset.id = previewId;
  wrapper.dataset.color = pendingColor;
  wrapper.classList.add('ann-preview');
  wrapper.title = '正在添加表格批注';
  tableBadge(wrapper).textContent = '+';
}

function showSelectionPreview(range) {
  clearPreviewHighlight();
  previewId = '__preview_' + Date.now().toString(36);
  const info = captureRange(range);
  const ok = highlightOffsets(info, previewId) || highlightText(pendingText, previewId);
  if (!ok) {
    previewId = null;
    return false;
  }
  document.querySelectorAll(`.ann-highlight[data-id="${previewId}"]`).forEach(mark => {
    mark.classList.add('ann-preview');
    mark.dataset.color = pendingColor;
    mark.title = '正在添加批注';
  });
  return true;
}

function clearPreviewHighlight() {
  if (!previewId) return;
  removeHighlight(previewId);
  previewId = null;
}

function promotePreview(realId) {
  if (!previewId) return false;
  if (annotations[realId]?.type === 'image') {
    const wrapper = document.querySelector(`.ann-image-wrap[data-id="${previewId}"]`);
    if (!wrapper) return false;
    wrapper.dataset.id = realId;
    wrapper.dataset.color = annotationColor(realId);
    wrapper.classList.remove('ann-preview');
    wrapper.title = annotations[realId]?.note || '';
    imageBadge(wrapper).textContent = '';
    previewId = null;
    return true;
  }
  if (annotations[realId]?.type === 'table') {
    const wrapper = document.querySelector(`.ann-table-wrap[data-id="${previewId}"]`);
    if (!wrapper) return false;
    wrapper.dataset.id = realId;
    wrapper.dataset.color = annotationColor(realId);
    wrapper.classList.remove('ann-preview');
    wrapper.title = annotations[realId]?.note || '';
    tableBadge(wrapper).textContent = '';
    previewId = null;
    return true;
  }
  const marks = Array.from(document.querySelectorAll(`.ann-highlight[data-id="${previewId}"]`));
  marks.forEach(mark => {
    mark.dataset.id = realId;
    mark.dataset.color = annotationColor(realId);
    mark.classList.remove('ann-preview');
    mark.title = annotations[realId]?.note || '';
    mark.onclick = () => jumpToCard(realId);
  });
  previewId = null;
  return marks.length > 0;
}

function applyStoredRangeHighlight(rangeInfo, id) {
  return highlightOffsets(rangeInfo, id);
}

// ═══════════════════════════════════════════
//  Save Annotation
// ═══════════════════════════════════════════
function saveAnnotation() {
  const note = document.getElementById('popup-ta').value.trim();
  if (!note) { closePopup(); return; }

  const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  if (pendingAnnotationType === 'image') {
    annotations[id] = {
      id,
      type: 'image',
      imageIndex: pendingImageIndex,
      selectedText: pendingText,
      note,
      color: pendingColor,
      timestamp: new Date().toISOString()
    };
    const highlighted = promotePreview(id) || applyImageAnnotation(id);
    if (!highlighted) console.warn('Could not find image to annotate:', pendingText);
  } else if (pendingAnnotationType === 'table') {
    annotations[id] = {
      id,
      type: 'table',
      tableIndex: pendingTableIndex,
      selectedText: pendingText,
      note,
      color: pendingColor,
      timestamp: new Date().toISOString()
    };
    const highlighted = promotePreview(id) || applyTableAnnotation(id);
    if (!highlighted) console.warn('Could not find table to annotate:', pendingText);
  } else {
    annotations[id] = {
      id,
      type: 'text',
      selectedText: pendingText,
      note,
      color: pendingColor,
      range: pendingRangeInfo,
      timestamp: new Date().toISOString()
    };

    const highlighted = promotePreview(id) ||
      (pendingRangeInfo && applyStoredRangeHighlight(pendingRangeInfo, id)) ||
      highlightText(pendingText, id);
    if (!highlighted) {
      // Text might have already been highlighted; still save the note
      console.warn('Could not find text to highlight:', pendingText.slice(0, 40));
    }
  }

  closePopup(true);
  renderSidebar();
  persistLocalBackup();
  triggerAutoSave();
}

function makeHighlight(text, annId) {
  const mark = document.createElement('mark');
  mark.className = 'ann-highlight';
  mark.dataset.id = annId;
  mark.dataset.color = annId === previewId ? pendingColor : annotationColor(annId);
  mark.title = annotations[annId]?.note || '';
  mark.onclick = () => jumpToCard(annId);
  mark.appendChild(document.createTextNode(text));
  return mark;
}

function wrapTextSlice(node, start, end, annId) {
  const text = node.nodeValue;
  start = Math.max(0, Math.min(start, text.length));
  end = Math.max(start, Math.min(end, text.length));
  if (end <= start) return false;

  const parent = node.parentNode;
  const frag = document.createDocumentFragment();
  if (start > 0) frag.appendChild(document.createTextNode(text.slice(0, start)));
  frag.appendChild(makeHighlight(text.slice(start, end), annId));
  if (end < text.length) frag.appendChild(document.createTextNode(text.slice(end)));
  parent.replaceChild(frag, node);
  return true;
}

// ═══════════════════════════════════════════
//  Highlight Text in Article
// ═══════════════════════════════════════════
function highlightOffsets(info, annId) {
  if (!info || typeof info.start !== 'number' || typeof info.end !== 'number') return false;
  const start = Math.min(info.start, info.end);
  const end = Math.max(info.start, info.end);
  if (end <= start) return false;

  const targets = textNodeSpans().filter(span => {
    if (span.end <= start || span.start >= end) return false;
    const parent = span.node.parentElement;
    if (!span.node.nodeValue.trim()) return false;
    if (parent?.closest('.ann-highlight, pre, code')) return false;
    return true;
  });

  let count = 0;
  targets.forEach(span => {
    const localStart = Math.max(0, start - span.start);
    const localEnd = Math.min(span.node.nodeValue.length, end - span.start);
    if (wrapTextSlice(span.node, localStart, localEnd, annId)) count++;
  });
  return count > 0;
}

function highlightText(selectedText, annId) {
  const content = document.getElementById('article-content');
  const walker  = document.createTreeWalker(content, NodeFilter.SHOW_TEXT);

  let node;
  while (node = walker.nextNode()) {
    // Skip text inside existing highlights or code blocks
    if (node.parentElement.closest('.ann-highlight, pre, code')) continue;

    const idx = node.textContent.indexOf(selectedText);
    if (idx === -1) continue;

    try {
      const range = document.createRange();
      range.setStart(node, idx);
      range.setEnd(node, idx + selectedText.length);

      const mark = makeHighlight(selectedText, annId);
      range.surroundContents(mark);
      return true;
    } catch(e) {
      // surroundContents fails when selection crosses element boundaries
      // Fall through to try the next text node
      continue;
    }
  }
  return false;
}

function refreshAnnotationNumbers() {
  document.querySelectorAll('.ann-highlight[data-num]').forEach(mark => mark.removeAttribute('data-num'));
  document.querySelectorAll('.ann-image-badge').forEach(badge => badge.textContent = '');
  document.querySelectorAll('.ann-table-badge').forEach(badge => badge.textContent = '');
  sortedAnnotationIds().forEach((id, i) => {
    const a = annotations[id];
    if (a?.type === 'image') {
      applyImageAnnotation(id, i + 1);
    } else if (a?.type === 'table') {
      applyTableAnnotation(id, i + 1);
    } else {
      const marks = Array.from(document.querySelectorAll(`.ann-highlight[data-id="${id}"]`));
      marks.forEach(mark => mark.dataset.color = annotationColor(id));
      if (marks.length) marks[marks.length - 1].dataset.num = String(i + 1);
    }
  });
}

function removeHighlight(annId) {
  removeImageAnnotation(annId);
  removeTableAnnotation(annId);
  document.querySelectorAll(`.ann-highlight[data-id="${annId}"]`).forEach(mark => {
    const parent = mark.parentNode;
    while (mark.firstChild) parent.insertBefore(mark.firstChild, mark);
    parent.removeChild(mark);
    parent.normalize();
  });
}

// ═══════════════════════════════════════════
//  Delete Annotation
// ═══════════════════════════════════════════
function deleteAnnotation(id) {
  if (!confirm('删除这条批注？')) return;
  if (editingAnnotationId === id) editingAnnotationId = null;
  delete annotations[id];
  removeHighlight(id);
  renderSidebar();
  persistLocalBackup();
  triggerAutoSave();
}

function editAnnotation(id) {
  const a = annotations[id];
  if (!a) return;
  editingAnnotationId = id;
  renderSidebar();
  requestAnimationFrame(() => {
    const input = document.getElementById('edit-note-' + id);
    if (!input) return;
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
    positionAnnotationCards();
  });
}

function cancelEditAnnotation(id) {
  if (editingAnnotationId !== id) return;
  editingAnnotationId = null;
  renderSidebar();
}

function saveEditedAnnotation(id) {
  const a = annotations[id];
  const input = document.getElementById('edit-note-' + id);
  if (!a || !input) return;
  const next = input.value;
  const note = next.trim();
  if (!note) return;
  a.note = note;
  a.updatedAt = new Date().toISOString();
  document.querySelectorAll(`.ann-highlight[data-id="${id}"]`).forEach(mark => mark.title = note);
  document.querySelectorAll(`.ann-image-wrap[data-id="${id}"]`).forEach(wrapper => wrapper.title = note);
  document.querySelectorAll(`.ann-table-wrap[data-id="${id}"]`).forEach(wrapper => wrapper.title = note);
  editingAnnotationId = null;
  renderSidebar();
  persistLocalBackup();
  triggerAutoSave();
}

function handleEditKey(event, id) {
  if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
    event.preventDefault();
    saveEditedAnnotation(id);
  } else if (event.key === 'Escape') {
    event.preventDefault();
    cancelEditAnnotation(id);
  }
}

function changeAnnotationColor(id, color) {
  const a = annotations[id];
  if (!a) return;
  a.color = normalizeColor(color);
  a.updatedAt = new Date().toISOString();
  document.querySelectorAll(`.ann-highlight[data-id="${id}"]`).forEach(mark => mark.dataset.color = a.color);
  document.querySelectorAll(`.ann-image-wrap[data-id="${id}"]`).forEach(wrapper => wrapper.dataset.color = a.color);
  document.querySelectorAll(`.ann-table-wrap[data-id="${id}"]`).forEach(wrapper => wrapper.dataset.color = a.color);
  renderSidebar();
  persistLocalBackup();
  triggerAutoSave();
}

// ═══════════════════════════════════════════
//  Sidebar
// ═══════════════════════════════════════════
function renderSidebar() {
  const list = document.getElementById('ann-list');
  const ids  = sortedAnnotationIds();
  document.getElementById('ann-count').textContent = ids.length;
  refreshAnnotationNumbers();

  if (!ids.length) {
    list.innerHTML = '<div class="ann-empty">还没有批注<br>选中文字开始记录</div>';
    drawAnnotationConnectors();
    return;
  }

  const cards = ids.map((id, i) => {
    const a = annotations[id];
    const color = normalizeColor(a.color);
    const quote = a.selectedText || (a.type === 'image' ? '图片批注' : (a.type === 'table' ? '表格批注' : ''));
    const isEditing = editingAnnotationId === id;
    const noteHtml = isEditing
      ? `<div class="card-editor" onclick="event.stopPropagation()">
          <textarea class="card-note-input" id="edit-note-${id}" onkeydown="handleEditKey(event,'${id}')">${esc(a.note)}</textarea>
        </div>`
      : `<div class="card-note">${esc(a.note)}</div>`;
    const actionHtml = isEditing
      ? `<button class="btn btn-sm btn-primary" onclick="event.stopPropagation();saveEditedAnnotation('${id}')">保存</button>
        <button class="btn btn-sm btn-ghost" onclick="event.stopPropagation();cancelEditAnnotation('${id}')">取消</button>`
      : `<button class="btn btn-sm btn-ghost" onclick="event.stopPropagation();editAnnotation('${id}')">编辑</button>
        <button class="btn btn-sm btn-danger" onclick="event.stopPropagation();deleteAnnotation('${id}')">删除</button>`;
    const swatchesHtml = isEditing ? '' : `<div class="ann-swatches" onclick="event.stopPropagation()">
          <button type="button" class="ann-swatch ${color === 'yellow' ? 'active' : ''}" data-color="yellow" title="黄色" aria-label="黄色" onclick="changeAnnotationColor('${id}','yellow')"></button>
          <button type="button" class="ann-swatch ${color === 'green' ? 'active' : ''}" data-color="green" title="绿色" aria-label="绿色" onclick="changeAnnotationColor('${id}','green')"></button>
          <button type="button" class="ann-swatch ${color === 'red' ? 'active' : ''}" data-color="red" title="红色" aria-label="红色" onclick="changeAnnotationColor('${id}','red')"></button>
        </div>`;
    return `<div class="ann-card ${isEditing ? 'editing' : ''}" id="card-${id}" data-color="${color}" onclick="jumpToHighlight('${id}')">
      <div class="card-num">批注 ${i + 1}</div>
      <div class="card-quote">${esc(quote.slice(0, 80))}${quote.length > 80 ? '…' : ''}</div>
      ${noteHtml}
      <div class="card-actions">
        ${actionHtml}
        ${swatchesHtml}
      </div>
    </div>`;
  }).join('');

  list.innerHTML = `<div class="ann-rail" id="ann-rail">${cards}</div>`;
  requestAnimationFrame(positionAnnotationCards);
}

function positionAnnotationCards() {
  const body = document.getElementById('ann-list');
  const rail = document.getElementById('ann-rail');
  const article = document.querySelector('.article-area');
  if (!body || !rail || !article) {
    drawAnnotationConnectors();
    return;
  }

  const ids = sortedAnnotationIds();
  if (window.matchMedia('(max-width: 860px)').matches) {
    ids.forEach(id => {
      const card = document.getElementById('card-' + id);
      if (!card) return;
      card.style.display = '';
      card.style.visibility = '';
      card.style.pointerEvents = '';
      card.style.top = '';
    });
    drawAnnotationConnectors();
    return;
  }

  const bodyRect = body.getBoundingClientRect();
  let lastBottom = -Infinity;
  const gap = 12;

  ids.forEach(id => {
    const card = document.getElementById('card-' + id);
    if (card) {
      card.style.display = '';
      card.style.visibility = 'hidden';
      card.style.pointerEvents = 'none';
    }
  });

  ids.forEach(id => {
    const card = document.getElementById('card-' + id);
    if (!card) return;

    const anchor = annotationAnchorRect(id, article.getBoundingClientRect());
    if (!anchor) return;
    const desired = anchor.top - bodyRect.top - 8;
    const height = card.offsetHeight || 120;
    if (desired < gap || desired > bodyRect.height - gap) return;

    let top = Math.max(desired, lastBottom + gap);
    if (top + height > bodyRect.height - gap) return;
    card.style.visibility = '';
    card.style.pointerEvents = '';
    card.style.top = Math.round(top) + 'px';
    lastBottom = top + height;
  });
  drawAnnotationConnectors();
  requestAnimationFrame(drawAnnotationConnectors);
}

function annotationTextAnchor(marks, articleRect) {
  const rects = [];
  marks.forEach(mark => {
    Array.from(mark.getClientRects()).forEach(rect => {
      if (rect.width <= 0 || rect.height <= 0) return;
      if (rect.bottom < articleRect.top || rect.top > articleRect.bottom) return;
      rects.push(rect);
    });
  });
  if (!rects.length) return null;

  return rects.reduce((best, rect) => {
    if (!best) return rect;
    if (rect.right > best.right + 1) return rect;
    if (Math.abs(rect.right - best.right) <= 1 && rect.top < best.top) return rect;
    return best;
  }, null);
}

function annotationAnchorRect(id, articleRect) {
  const a = annotations[id];
  if (a?.type === 'image') {
    const img = imageByIndex(a.imageIndex);
    const target = img?.closest('.ann-image-wrap') || img;
    if (!target) return null;
    const rect = target.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    if (rect.bottom < articleRect.top || rect.top > articleRect.bottom) return null;
    return rect;
  }
  if (a?.type === 'table') {
    const table = tableByIndex(a.tableIndex);
    const target = table?.closest('.ann-table-wrap') || table;
    if (!target) return null;
    const rect = target.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    if (rect.bottom < articleRect.top || rect.top > articleRect.bottom) return null;
    return rect;
  }
  const marks = Array.from(document.querySelectorAll(`.ann-highlight[data-id="${id}"]`));
  if (!marks.length) return null;
  return annotationTextAnchor(marks, articleRect);
}

function drawAnnotationConnectors() {
  const svg = document.getElementById('ann-connectors');
  const layout = document.querySelector('.layout');
  const article = document.querySelector('.article-area');
  const body = document.getElementById('ann-list');
  if (!svg || !layout || !article || !body || window.matchMedia('(max-width: 860px)').matches) {
    if (svg) svg.innerHTML = '';
    return;
  }

  const layoutRect = layout.getBoundingClientRect();
  const articleRect = article.getBoundingClientRect();
  const bodyRect = body.getBoundingClientRect();
  svg.setAttribute('viewBox', `0 0 ${layoutRect.width} ${layoutRect.height}`);
  svg.setAttribute('width', layoutRect.width);
  svg.setAttribute('height', layoutRect.height);

  const strokeByColor = {
    yellow: '#d97706',
    green: '#16a34a',
    red: '#dc2626'
  };
  const paths = [];
  sortedAnnotationIds().forEach(id => {
    const card = document.getElementById('card-' + id);
    if (!card) return;
    if (card.style.visibility === 'hidden') return;

    const markRect = annotationAnchorRect(id, articleRect);
    const cardRect = card.getBoundingClientRect();
    if (!markRect) return;
    if (cardRect.bottom < bodyRect.top || cardRect.top > bodyRect.bottom) return;

    const x1 = markRect.right - layoutRect.left + 8;
    const y1 = markRect.top + markRect.height / 2 - layoutRect.top;
    const x2 = cardRect.left - layoutRect.left - 8;
    const y2 = Math.min(cardRect.top + 28, cardRect.bottom - 18) - layoutRect.top;
    const mid = Math.max(x1 + 24, x1 + (x2 - x1) * .55);
    const stroke = strokeByColor[annotationColor(id)] || strokeByColor.yellow;
    paths.push(`<path stroke="${stroke}" d="M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${mid.toFixed(1)} ${y1.toFixed(1)}, ${mid.toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}"></path>`);
  });

  svg.innerHTML = paths.join('');
}

function jumpToHighlight(id) {
  const a = annotations[id];
  if (a?.type === 'image') {
    const img = imageByIndex(a.imageIndex);
    const target = img?.closest('.ann-image-wrap') || img;
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      document.querySelectorAll('.ann-image-wrap.ann-active').forEach(el => el.classList.remove('ann-active'));
      target.classList.add('ann-active');
      setTimeout(() => target.classList.remove('ann-active'), 1800);
      requestAnimationFrame(positionAnnotationCards);
      setTimeout(positionAnnotationCards, 350);
    }
    document.querySelectorAll('.ann-card').forEach(c => c.classList.remove('active'));
    document.getElementById('card-' + id)?.classList.add('active');
    return;
  }
  if (a?.type === 'table') {
    const table = tableByIndex(a.tableIndex);
    const target = table?.closest('.ann-table-wrap') || table;
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      document.querySelectorAll('.ann-table-wrap.ann-active').forEach(el => el.classList.remove('ann-active'));
      target.classList.add('ann-active');
      setTimeout(() => target.classList.remove('ann-active'), 1800);
      requestAnimationFrame(positionAnnotationCards);
      setTimeout(positionAnnotationCards, 350);
    }
    document.querySelectorAll('.ann-card').forEach(c => c.classList.remove('active'));
    document.getElementById('card-' + id)?.classList.add('active');
    return;
  }
  const marks = Array.from(document.querySelectorAll(`.ann-highlight[data-id="${id}"]`));
  if (marks.length) {
    marks[0].scrollIntoView({ behavior: 'smooth', block: 'center' });
    document.querySelectorAll('.ann-highlight.ann-active').forEach(m => m.classList.remove('ann-active'));
    marks.forEach(mark => mark.classList.add('ann-active'));
    setTimeout(() => marks.forEach(mark => mark.classList.remove('ann-active')), 1800);
    requestAnimationFrame(positionAnnotationCards);
    setTimeout(positionAnnotationCards, 350);
  }
  // Highlight the card too
  document.querySelectorAll('.ann-card').forEach(c => c.classList.remove('active'));
  document.getElementById('card-' + id)?.classList.add('active');
}

function jumpToCard(id) {
  const card = document.getElementById('card-' + id);
  if (card) {
    positionAnnotationCards();
    card.classList.add('active');
    setTimeout(() => card.classList.remove('active'), 1500);
  }
}

// ═══════════════════════════════════════════
//  File System Access API — Auto Save
// ═══════════════════════════════════════════
async function requestSaveAccess() {
  if (!window.showOpenFilePicker) {
    alert('您的浏览器不支持直接写回本地文件，请使用 Chrome 或 Edge 打开。');
    return;
  }
  try {
    setSaveStatus('请选择当前 index.html', 'saving');
    const [handle] = await window.showOpenFilePicker({
      types: [{ description: 'HTML Files', accept: { 'text/html': ['.html'] } }],
      multiple: false
    });
    if (!(await ensureWritePermission(handle, true))) {
      setSaveStatus('未授权写入', '');
      return;
    }
    fileHandle = handle;
    await rememberFileHandle(handle);
    dismissBanner();
    setSaveStatus('已授权', 'saved');
    // Do an immediate save to confirm it works
    await doSave();
  } catch(e) {
    setSaveStatus('', '');
  }
}

function dismissBanner() {
  document.getElementById('auth-banner').classList.add('hidden');
}

function openFileHandleDB() {
  return new Promise(resolve => {
    if (!window.indexedDB) return resolve(null);
    const req = indexedDB.open(fileHandleDbName, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(fileHandleStoreName)) db.createObjectStore(fileHandleStoreName);
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(null);
    req.onblocked = () => resolve(null);
  });
}

async function rememberFileHandle(handle) {
  try {
    const db = await openFileHandleDB();
    if (!db) return;
    await new Promise(resolve => {
      const tx = db.transaction(fileHandleStoreName, 'readwrite');
      tx.objectStore(fileHandleStoreName).put(handle, fileHandleKey);
      tx.oncomplete = resolve;
      tx.onerror = resolve;
      tx.onabort = resolve;
    });
    db.close();
  } catch(e) {}
}

async function getRememberedFileHandle() {
  try {
    const db = await openFileHandleDB();
    if (!db) return null;
    const handle = await new Promise(resolve => {
      const tx = db.transaction(fileHandleStoreName, 'readonly');
      const req = tx.objectStore(fileHandleStoreName).get(fileHandleKey);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    });
    db.close();
    return handle;
  } catch(e) {
    return null;
  }
}

async function ensureWritePermission(handle, shouldRequest = false) {
  try {
    if (!handle?.queryPermission) return true;
    const opts = { mode: 'readwrite' };
    let permission = await handle.queryPermission(opts);
    if (permission === 'granted') return true;
    if (shouldRequest && handle.requestPermission) {
      permission = await handle.requestPermission(opts);
      return permission === 'granted';
    }
  } catch(e) {}
  return false;
}

async function restoreFileHandle() {
  const handle = await getRememberedFileHandle();
  if (!handle) return;
  if (await ensureWritePermission(handle, false)) {
    fileHandle = handle;
    dismissBanner();
    setSaveStatus('已授权', 'saved');
  }
}

let saveTimer = null;
async function saveCurrentFile() {
  if (!fileHandle) {
    await requestSaveAccess();
    return;
  }
  if (!(await ensureWritePermission(fileHandle, true))) {
    setSaveStatus('未授权写入', '');
    return;
  }
  await doSave();
}

function triggerAutoSave() {
  if (!fileHandle) return;
  clearTimeout(saveTimer);
  setSaveStatus('保存中…', 'saving');
  saveTimer = setTimeout(doSave, 600);
}

async function doSave() {
  if (!fileHandle) return;
  try {
    const html = buildSaveHTML();
    const writable = await fileHandle.createWritable();
    await writable.write(html);
    await writable.close();
    setSaveStatus('已保存 ' + new Date().toLocaleTimeString('zh-CN', {hour:'2-digit',minute:'2-digit'}), 'saved');
  } catch(e) {
    setSaveStatus('保存失败', '');
    console.error('Save error:', e);
  }
}

function setSaveStatus(text, cls) {
  const el = document.getElementById('save-status');
  el.textContent = text;
  el.className = 'save-status ' + (cls || '');
}

// ═══════════════════════════════════════════
//  Build HTML for saving (clean, no highlights)
// ═══════════════════════════════════════════
function buildSaveHTML() {
  // Clone DOM
  const clone = document.documentElement.cloneNode(true);

  // Remove highlight marks (keep text)
  clone.querySelectorAll('.ann-highlight').forEach(mark => {
    const parent = mark.parentNode;
    while (mark.firstChild) parent.insertBefore(mark.firstChild, mark);
    parent.removeChild(mark);
  });
  clone.querySelectorAll('.ann-image-wrap').forEach(wrapper => {
    Array.from(wrapper.childNodes).forEach(child => {
      if (child.nodeType === 1 && child.classList.contains('ann-image-badge')) return;
      wrapper.parentNode.insertBefore(child, wrapper);
    });
    wrapper.remove();
  });
  clone.querySelectorAll('.ann-table-wrap').forEach(wrapper => {
    Array.from(wrapper.childNodes).forEach(child => {
      if (child.nodeType === 1 && child.classList.contains('ann-table-badge')) return;
      wrapper.parentNode.insertBefore(child, wrapper);
    });
    wrapper.remove();
  });
  clone.querySelector('#article-content')?.normalize();

  // Update annotations JSON
  const annScript = clone.querySelector('#__annotations__');
  if (annScript) annScript.textContent = JSON.stringify(annotations).replace(/</g, '\\u003c');

  // Remove popup / open states
  clone.querySelector('#ann-popup')?.classList.remove('open');
  clone.querySelector('#auth-banner')?.classList.add('hidden');
  const saveStatus = clone.querySelector('#save-status');
  if (saveStatus) {
    saveStatus.textContent = '';
    saveStatus.className = 'save-status';
  }
  const connectors = clone.querySelector('#ann-connectors');
  if (connectors) connectors.innerHTML = '';

  return '<!DOCTYPE html>\n' + clone.outerHTML;
}

// ═══════════════════════════════════════════
//  Code block copy buttons
// ═══════════════════════════════════════════
document.querySelectorAll('pre').forEach(pre => {
  const btn = document.createElement('button');
  btn.className   = 'copy-btn';
  btn.textContent = '复制';
  btn.onclick     = () => {
    navigator.clipboard.writeText(pre.querySelector('code')?.innerText || pre.innerText);
    btn.textContent = '已复制';
    setTimeout(() => btn.textContent = '复制', 2000);
  };
  pre.appendChild(btn);
});

// ═══════════════════════════════════════════
//  Restore annotations on load
// ═══════════════════════════════════════════
function restoreAnnotations() {
  const ids = sortedAnnotationIds();
  if (!ids.length) return;
  ids.forEach(id => {
    const a = annotations[id];
    const ok = a?.type === 'image'
      ? applyImageAnnotation(id)
      : (a?.type === 'table'
        ? applyTableAnnotation(id)
        : ((a.range && highlightOffsets(a.range, id)) || highlightText(a.selectedText, id)));
    if (!ok) console.warn('Could not restore annotation:', id);
  });
  renderSidebar();
}

// ═══════════════════════════════════════════
//  Helpers
// ═══════════════════════════════════════════
function esc(s) {
  return String(s)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// Init
restoreSidebarWidth();
initSidebarResize();
setSaveStatus('', '');
restoreFileHandle();
restoreAnnotations();
document.querySelector('.article-area')?.addEventListener('scroll', () => {
  requestAnimationFrame(positionAnnotationCards);
}, { passive: true });
window.addEventListener('resize', () => {
  const current = parseInt(getComputedStyle(document.documentElement).getPropertyValue('--sidebar-width'), 10);
  if (Number.isFinite(current)) applySidebarWidth(current);
  requestAnimationFrame(positionAnnotationCards);
});
document.querySelectorAll('#article-content img').forEach(img => {
  if (!img.complete) img.addEventListener('load', () => requestAnimationFrame(positionAnnotationCards), { once: true });
});
requestAnimationFrame(positionAnnotationCards);
</script>
</body>
</html>
"""

# ─────────────────────────────────────────
#  Content Extraction
# ─────────────────────────────────────────
JUNK_TAGS   = ['script','style','nav','header','footer','aside',
               'noscript','iframe[class*=ad]','ins']
JUNK_ATTRS  = {'class': re.compile(
    r'(nav|menu|sidebar|footer|header|comment|share|social|related|recommend|'
    r'advert|banner|cookie|popup|modal|breadcrumb|tag-list|widget)', re.I)}
URL_ATTRS = {'href', 'src', 'poster', 'data-src', 'data-lazy-src'}
SAFE_SCHEMES = {'', 'http', 'https', 'mailto', 'tel', 'file'}

CONTENT_SELECTORS = [
    '.counter-container', '[class*="counter-container"]',
    '.post-content', '.entry-content', '.article-body', '.article-content',
    '.post-body', '.content-body', '.story-body', '.blog-content',
    '.prose', '[class*="prose"]',
    'main', '[role="main"]', 'article',
    '#article-content', '#main-content', '#post-content',
]

# ─────────────────────────────────────────
#  HTTP / file loading
# ─────────────────────────────────────────
SESS = requests.Session()
SESS.headers['User-Agent'] = (
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

MOJIBAKE_REPLACEMENTS = {
    'â': '—',
    'â': '–',
    'â': '‘',
    'â': '’',
    'â': '“',
    'â': '”',
    'â¦': '…',
    'â': '→',
    'â': '←',
    'â': '↔',
    'Â·': '·',
    'Â ': ' ',
    'Â\xa0': ' ',
    'Ã©': 'é',
    'Ã¨': 'è',
    'Ã¡': 'á',
    'Ã ': 'à',
    'Ã­': 'í',
    'Ã³': 'ó',
    'Ãº': 'ú',
    'Ã±': 'ñ',
    'Ã¼': 'ü',
    'Ã¶': 'ö',
    'Ã¤': 'ä',
    'ÃÉ': 'É',
}

def repair_mojibake(text):
    if not text:
        return text
    if any(marker in text for marker in ('Ã', 'Â', 'â', 'â')):
        try:
            repaired = text.encode('latin-1').decode('utf-8')
            if sum(repaired.count(m) for m in ('Ã', 'Â', 'â', 'â')) < sum(text.count(m) for m in ('Ã', 'Â', 'â', 'â')):
                text = repaired
        except UnicodeError:
            pass
        for bad, good in MOJIBAKE_REPLACEMENTS.items():
            text = text.replace(bad, good)
        text = text.replace('Â', '')
    return text

def decode_html_bytes(raw, fallback_encoding=''):
    guessed = UnicodeDammit(raw, is_html=True)
    if guessed.unicode_markup:
        return repair_mojibake(guessed.unicode_markup)
    if fallback_encoding:
        try:
            return repair_mojibake(raw.decode(fallback_encoding, errors='replace'))
        except LookupError:
            pass
    return repair_mojibake(raw.decode('utf-8', errors='replace'))

def read_html_file(path):
    raw = Path(path).read_bytes()
    return decode_html_bytes(raw)

def fetch_remote_html(url):
    print(f"🌐 抓取 URL: {url}")
    r = SESS.get(url, timeout=30)
    r.raise_for_status()
    return decode_html_bytes(r.content, r.encoding or '')

def is_safe_url(value):
    if not value:
        return True
    parsed = urlparse(str(value).strip())
    return parsed.scheme.lower() in SAFE_SCHEMES

def sanitize_attributes(content_el):
    for el in content_el.find_all(True):
        for attr in list(el.attrs):
            lower = attr.lower()
            value = el.get(attr)
            if lower.startswith('on') or lower == 'style':
                del el.attrs[attr]
                continue
            if lower in URL_ATTRS and isinstance(value, str) and not is_safe_url(value):
                del el.attrs[attr]
            if lower == 'srcset' and isinstance(value, str):
                entries = [part.strip() for part in value.split(',') if part.strip()]
                safe_entries = [part for part in entries if is_safe_url(part.split()[0])]
                if safe_entries:
                    el.attrs[attr] = ', '.join(safe_entries)
                else:
                    del el.attrs[attr]

def class_text(el):
    value = el.get('class', '') if getattr(el, 'attrs', None) else ''
    if isinstance(value, list):
        return ' '.join(value)
    return str(value or '')

def absolutize_links(content_el, base_url):
    if not base_url:
        return
    for el in content_el.find_all(True):
        for attr in ('href', 'poster'):
            value = el.get(attr)
            if not value or str(value).startswith(('#', 'mailto:', 'tel:', 'data:')):
                continue
            el[attr] = urljoin(base_url, value)

def find_main_content(soup):
    candidates = []
    for sel in CONTENT_SELECTORS:
        for el in soup.select(sel):
            if el and len(el.get_text(' ', strip=True)) > 200:
                candidates.append(el)

    if not candidates:
        candidates = [
            el for el in soup.find_all(['div', 'section'])
            if len(el.get_text(' ', strip=True)) > 200
        ]

    def score(el):
        text = el.get_text(' ', strip=True)
        text_len = len(text)
        if text_len < 200:
            return -1

        classes = class_text(el)
        marker = ' '.join([el.name or '', classes, str(el.get('id', ''))])
        links = el.find_all('a')
        link_text_len = sum(len(a.get_text(' ', strip=True)) for a in links)
        link_density = link_text_len / max(text_len, 1)
        paragraph_count = len(el.find_all('p'))
        heading_count = len(el.find_all(re.compile('^h[1-6]$')))
        score_value = text_len + paragraph_count * 90 + heading_count * 45

        if el.name == 'main':
            score_value += 600
        if el.name == 'article':
            score_value += 300
        if re.search(r'(article|post|entry|story|content|prose|counter-container)', marker, re.I):
            score_value += 1200
        if re.search(r'counter-container', marker, re.I):
            score_value += 8000
        if re.search(r'(^|\s)prose(\s|$)', marker, re.I):
            score_value += 2000
        if re.search(r'(related|recommend|popular|card|teaser|promo|nav|footer|sidebar)', marker, re.I):
            score_value -= 1800
        if link_density > 0.45:
            score_value -= int(text_len * 0.7)
        return score_value

    if candidates:
        return max(candidates, key=score)
    return soup.body or soup

def clean_content(content_el):
    # Remove framework-specific duplicate content that is intentionally hidden
    # in the human-readable view, such as Parallel's machine-mode markdown spans.
    for el in list(content_el.find_all(True)):
        if 'not-machine:hidden' in class_text(el):
            el.decompose()

    # Remove junk elements
    for tag in JUNK_TAGS:
        if '[' in tag:
            name, attr = tag.split('[', 1)
            attr = attr.rstrip(']')
            k, v = attr.split('*=')
            for el in content_el.find_all(name, class_=re.compile(v, re.I)):
                el.decompose()
        else:
            for el in content_el.find_all(tag):
                el.decompose()

    # Remove elements matching junk attribute patterns
    for el in content_el.find_all(True):
        if not getattr(el, 'attrs', None):
            continue
        for attr, pattern in JUNK_ATTRS.items():
            val = el.get(attr, '')
            if isinstance(val, list): val = ' '.join(val)
            if pattern.search(val):
                el.decompose()
                break

    # Remove HTML comments
    for comment in content_el.find_all(string=lambda t: isinstance(t, Comment)):
        comment.extract()

    sanitize_attributes(content_el)
    return content_el

def extract_title(soup, url):
    # og:title is usually the most accurate article title
    for sel in ['meta[property="og:title"]', 'meta[name="twitter:title"]']:
        el = soup.select_one(sel)
        if el:
            t = el.get('content', '').strip()
            if t and len(t) > 3:
                return t[:120]
    # Then try h1 inside main content area
    for content_sel in CONTENT_SELECTORS:
        area = soup.select_one(content_sel)
        if area:
            h1 = area.find('h1')
            if h1:
                t = h1.get_text(strip=True)
                if t and len(t) > 3:
                    return t[:120]
    # Fall back to page <title>
    title_el = soup.select_one('title')
    if title_el:
        t = title_el.get_text(strip=True)
        if t and len(t) > 3:
            return t[:120]
    return urlparse(url).path.split('/')[-1] or 'Article'

def extract_meta(soup):
    author = (soup.select_one('meta[name="author"]') or
              soup.select_one('meta[property="article:author"]'))
    author = author.get('content', '') if author else ''

    date = (soup.select_one('meta[property="article:published_time"]') or
            soup.select_one('meta[name="date"]') or
            soup.select_one('time'))
    if date:
        date = date.get('content') or date.get('datetime') or date.get_text(strip=True)
        date = (date or '')[:10]
    else:
        date = ''
    return author.strip(), date.strip()

def download_asset(src_url, assets_dir):
    """下载图片到 assets 文件夹，返回本地相对路径"""
    try:
        r = SESS.get(src_url, timeout=15, stream=True)
        r.raise_for_status()
        # 用 URL hash 做文件名，保留扩展名
        ext = src_url.split('?')[0].rsplit('.', 1)[-1].lower()
        if ext not in ('jpg','jpeg','png','gif','webp','svg','avif','bmp'):
            ct = r.headers.get('content-type', '')
            ext_map = {'jpeg':'jpg','png':'png','gif':'gif','webp':'webp','svg+xml':'svg'}
            ext = next((v for k,v in ext_map.items() if k in ct), 'jpg')
        h  = hashlib.md5(src_url.encode()).hexdigest()[:10]
        fn = f"{h}.{ext}"
        fp = assets_dir / fn
        if not fp.exists():
            with open(fp, 'wb') as f:
                for chunk in r.iter_content(8192):
                    f.write(chunk)
        return f"assets/{fn}"
    except Exception as e:
        print(f"  ⚠ 图片下载失败（保留外链）: {src_url[:60]}... — {e}", file=sys.stderr)
        return None

def localise_srcset(value, base_url, assets_dir):
    entries = []
    changed = False
    for part in value.split(','):
        tokens = part.strip().split()
        if not tokens:
            continue
        src = tokens[0]
        descriptor = ' '.join(tokens[1:])
        if src.startswith('data:'):
            entries.append(part.strip())
            continue
        full = urljoin(base_url, src)
        local = download_asset(full, assets_dir)
        if local:
            changed = True
            entries.append(f"{local} {descriptor}".strip())
        else:
            entries.append(part.strip())
    return ', '.join(entries) if changed else value

def localise_images(content_el, base_url, assets_dir):
    for img in content_el.find_all('img'):
        src = img.get('src') or img.get('data-src') or img.get('data-lazy-src')
        if not src or src.startswith('data:'):
            continue
        full = urljoin(base_url, src)
        local = download_asset(full, assets_dir)
        if local:
            img['src'] = local
            img.attrs.pop('data-src', None)
            img.attrs.pop('data-lazy-src', None)
            img.attrs.pop('srcset', None)
            img.attrs.pop('sizes', None)
            picture = img.find_parent('picture')
            if picture:
                for source in picture.find_all('source'):
                    source.decompose()
        img.attrs.setdefault('loading', 'lazy')

    for el in content_el.find_all(['img', 'source']):
        srcset = el.get('srcset')
        if srcset:
            el['srcset'] = localise_srcset(srcset, base_url, assets_dir)

# ─────────────────────────────────────────
#  HTML Generation
# ─────────────────────────────────────────
def slugify_title(title, max_length=120):
    text = unicodedata.normalize('NFKC', title or '').casefold()
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "-", text, flags=re.UNICODE)
    text = text.replace("_", "-")
    text = re.sub(r"-+", "-", text).strip("-")
    if len(text) > max_length:
        text = text[:max_length].rsplit("-", 1)[0] or text[:max_length]
    return text or "article"

def make_folder_name(url, title):
    return slugify_title(title)

def unique_folder(output_dir, folder_name, overwrite=False):
    candidate = output_dir / folder_name
    if overwrite or not candidate.exists():
        return candidate
    i = 2
    while True:
        candidate = output_dir / f"{folder_name}-{i}"
        if not candidate.exists():
            return candidate
        i += 1

def effective_base_url(soup, original_url, html_path):
    if original_url:
        base = original_url
    elif html_path:
        base = Path(html_path).resolve().as_uri()
    else:
        base = ''

    base_tag = soup.find('base', href=True)
    if base_tag and base:
        return urljoin(base, base_tag['href'])
    return base

def extract_saved_annotations(soup):
    ann_script = soup.find('script', id='__annotations__')
    if not ann_script:
        return None
    raw = ann_script.string or ann_script.get_text() or ''
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None

def render_html(title, author, date, url, content_html, saved_annotations=None):
    # Build meta line
    meta_parts = []
    if author: meta_parts.append(f'<span>{html_escape(author)}</span>')
    if date:   meta_parts.append(f'<span>{html_escape(date[:10])}</span>')
    if url:
        safe_url = html_escape(url, quote=True)
        meta_parts.append(f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer">🔗 原文链接</a>')
    meta_html = '\n        '.join(meta_parts)

    html = HTML_TEMPLATE
    html = html.replace('ARTICLE_TITLE', html_escape(title))
    html = html.replace('ARTICLE_META',  meta_html)
    html = html.replace('ARTICLE_BODY',  content_html)
    annotations_json = json.dumps(saved_annotations, ensure_ascii=False).replace('<', '\\u003c')
    html = html.replace('SAVED_ANNOTATIONS', annotations_json)
    return html

# ─────────────────────────────────────────
#  Main
# ─────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--html',       default='',     help='本地 HTML 文件路径；传入后跳过远程抓取')
    ap.add_argument('--url',        default='',     help='原始文章 URL；未传 --html 时会直接抓取该 URL')
    ap.add_argument('--output-dir', default='.',    help='输出根目录')
    ap.add_argument('--overwrite',  action='store_true', help='允许覆盖同名输出目录')
    args = ap.parse_args()

    output_dir = Path(args.output_dir)
    base_url   = args.url.strip()
    html_path  = Path(args.html) if args.html else None

    if not html_path and not base_url:
        ap.error('必须提供 --url 或 --html')

    if html_path:
        print(f"📖 解析 HTML: {html_path}")
        raw_html = read_html_file(html_path)
    else:
        raw_html = fetch_remote_html(base_url)

    soup = BeautifulSoup(raw_html, 'lxml')
    saved_annotations = extract_saved_annotations(soup)
    asset_base_url = effective_base_url(soup, base_url, html_path)

    title  = extract_title(soup, base_url)
    author, date = extract_meta(soup)
    print(f"   标题: {title}")
    print(f"   作者: {author or '未知'}  日期: {date or '未知'}")

    # Find and clean main content
    content_el = find_main_content(soup)
    content_el = clean_content(content_el)
    absolutize_links(content_el, asset_base_url)
    sanitize_attributes(content_el)

    # Create output folder
    folder_name = make_folder_name(base_url, title)
    out_folder  = unique_folder(output_dir, folder_name, overwrite=args.overwrite)
    assets_dir  = out_folder / 'assets'
    out_folder.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(exist_ok=True)

    # Download images
    print("🖼  下载图片…")
    localise_images(content_el, asset_base_url, assets_dir)

    # Serialize content (keep inner HTML)
    content_html = content_el.decode_contents()

    # Generate index.html
    print("✍  生成 index.html…")
    html = render_html(title, author, date, base_url, content_html, saved_annotations)

    index_path = out_folder / 'index.html'
    index_path.write_text(html, encoding='utf-8')

    # Check if assets folder is empty, remove it
    try:
        if not any(assets_dir.iterdir()):
            assets_dir.rmdir()
    except Exception:
        pass

    print(f"\n✅ 完成！")
    print(f"OUTPUT: {out_folder.resolve()}")

if __name__ == '__main__':
    main()

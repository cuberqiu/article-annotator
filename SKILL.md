---
name: article-annotator
description: 将网页文章 URL 或本地 HTML 转换为可离线阅读和批注的 HTML 存档。适用于“帮我批注这篇文章”“把这个链接转成可批注 HTML”“annotate/read notes/阅读笔记/文章转换”等请求。生成结果包含正文清理、图片本地化、代码块复制、文字选中批注、批注编辑/删除，以及 Chrome/Edge 写回当前 HTML 文件保存。
---

# Article Annotator

把文章转换成一个自包含的 `index.html`。优先使用本 Skill 自带脚本完成抓取、清理、图片下载和模板生成。

执行脚本时，不要写死任何机器上的绝对路径。先把 `SKILL_DIR` 解析为当前 `SKILL.md` 所在目录，再用相对脚本路径：

```bash
SKILL_DIR="当前 SKILL.md 所在目录"
python3 "$SKILL_DIR/scripts/build_article.py" ...
```

输出目录由用户指定；若用户没有指定，默认使用当前工作目录，或在当前工作目录下创建 `article_read/`。

## 输出结构

```text
OUTPUT_DIR/
  {article-title-kebab}/
    index.html
    assets/
      {hash}.jpg
      {hash}.png
```

输出目录名只来自文章标题，不加域名前缀或日期后缀；标题会统一转小写，并用 `-` 连接单词。若同名目录已存在，脚本默认生成 `-2`、`-3` 后缀，避免覆盖已有批注；需要覆盖时显式传 `--overwrite`。

## URL 输入

使用当前环境的 Python 运行脚本。Codex 执行时应将 `SKILL_DIR` 替换为本 Skill 目录：

```bash
python3 "$SKILL_DIR/scripts/build_article.py" \
  --url "ARTICLE_URL" \
  --output-dir "OUTPUT_DIR"
```

脚本会抓取 URL、识别编码、提取正文、清理广告/导航/脚本、下载图片和 `srcset` 资源，并打印：

```text
OUTPUT: generated-folder
```

## 本地 HTML 输入

当网页需要登录、反爬、动态渲染，或远程抓取失败时，请用户在浏览器中保存完整 HTML，然后运行：

```bash
python3 "$SKILL_DIR/scripts/build_article.py" \
  --html "article.html" \
  --url "ORIGINAL_URL_IF_AVAILABLE" \
  --output-dir "OUTPUT_DIR"
```

`--url` 可为空，但提供它能让相对链接和图片路径解析更准确，也会在存档里显示原文链接。

## 交付给用户

生成后提取 `OUTPUT:` 路径，给出 `index.html`：

```text
已生成：generated-folder/index.html

在 Chrome 或 Edge 中打开。首次点击「保存到当前 HTML」或「选择当前文件」后，在文件选择器里选中当前 `index.html` 授权写入；之后批注会写回当前 HTML 文件。
```

## 注意事项

- 视频 iframe 保留外链，不下载。
- 图片下载失败时保留原始链接，不中断生成。
- 生成页支持选中文字时临时高亮、点击图片或表格添加备注、红/绿/黄三色重要性、保存后编号高亮、跨链接文本高亮、右侧批注按原文高度定位、正文/卡片虚线指引、正文/卡片双向定位、卡片内直接编辑备注、删除、拖拽调整批注栏宽度；虚线从高亮文字、图片或表格右侧边缘连接到卡片；滚动时只显示当前视口内能完整摆放的批注卡片，避免半截卡片和堆叠混乱；顶部工具栏的保存按钮用于写回当前 HTML，不提供另存下载存档，并会说明首次选择当前文件是浏览器安全授权要求。
- 若浏览器文件写入失败，页面会先用 `localStorage` 做本地备份；再次打开同一路径可恢复批注。用已生成的 `index.html` 作为输入重新生成时，脚本会保留其中已保存的批注 JSON。
- 自动保存依赖 File System Access API，仅 Chrome/Edge 支持。

# Article Annotator

Codex skill for turning web articles or local HTML files into self-contained, offline annotatable HTML archives.

## Features

- Extracts and cleans article content from a URL or local HTML file.
- Downloads article images into the generated archive when possible.
- Generates a single `index.html` with text, image, and table annotations.
- Supports yellow, green, and red annotation colors.
- Aligns sidebar notes with the corresponding article position and draws dashed guide lines.
- Saves annotations back into the current HTML file in Chrome or Edge after one-time file authorization.

## Install as a Codex Skill

Copy this folder into your Codex skills directory:

```bash
mkdir -p "$HOME/.codex/skills"
cp -R article-annotator "$HOME/.codex/skills/article-annotator"
```

Restart Codex or start a new session, then ask Codex to use `article-annotator`.

## Usage

From the skill directory:

```bash
python3 scripts/build_article.py \
  --url "https://example.com/article" \
  --output-dir "./article_read"
```

For a saved local HTML file:

```bash
python3 scripts/build_article.py \
  --html "./article.html" \
  --url "https://example.com/article" \
  --output-dir "./article_read"
```

The script prints the generated folder path:

```text
OUTPUT: article-title
```

Open `article-title/index.html` in Chrome or Edge. The first time you click "保存到当前 HTML", select the current `index.html` so the browser can grant write access. Later saves write annotations directly into that same HTML file.

## Requirements

Python 3.9+ is recommended. The script uses:

- `beautifulsoup4`
- `requests`
- `lxml`

If these packages are missing, the script attempts to install them into the current Python environment.

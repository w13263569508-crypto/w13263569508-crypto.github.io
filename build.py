import argparse
import html
import json
import posixpath
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

import yaml
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
TITLE = CONFIG["title"]
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}
FORMULA = re.compile(r'<span data-math="(\d+)"></span>')
FILENAME_SORT = re.compile(r"(\d+)")
MATH = []
WARNINGS = []

SECTION_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESERVED_SECTIONS = {"index", "projects", "about"}


def discover_sections(configured, content):
    """Keep configured overrides; append new content directories by slug."""
    sections = []
    seen = set()
    for section in configured:
        stage = section[0]
        if not SECTION_SLUG.fullmatch(stage) or stage in RESERVED_SECTIONS or stage in seen:
            raise ValueError(f"Invalid, reserved, or duplicate section slug: {stage}")
        seen.add(stage)
        sections.append(section)
    for directory in sorted(content.iterdir(), key=lambda item: (item.name.casefold(), item.name)):
        if directory.name.startswith(".") or directory.is_symlink() or not directory.is_dir():
            continue
        stage = directory.name
        if stage in seen:
            continue
        if not SECTION_SLUG.fullmatch(stage) or stage in RESERVED_SECTIONS:
            raise ValueError(f"Invalid or reserved section directory: content/{stage}; use a lowercase slug")
        title = stage
        sections.append((stage, title, f"收录「{title}」相关的笔记。", "按需阅读本栏目笔记。"))
    return sections


SECTIONS = discover_sections(CONFIG["sections"], ROOT / "content")
STAGE = {section[0]: section for section in SECTIONS}


@dataclass
class Note:
    stage: str
    source: Path
    route: str
    title: str
    body: str
    order: int
    summary: str


def natural(s):
    return [int(part) if part.isdecimal() else part.casefold() for part in FILENAME_SORT.split(s)]


def link(current, target):
    return quote(posixpath.relpath(target, posixpath.dirname(current) or "."), safe="/-._~")


def read_notes():
    notes = []
    for stage, *_ in SECTIONS:
        directory = ROOT / "content" / stage
        for path in directory.rglob("*"):
            if path.suffix.lower() != ".md" or path.is_symlink() or not path.is_file():
                continue
            source = path.read_text(encoding="utf-8-sig").strip()
            metadata = {}
            if source.startswith("---\n"):
                header, delimiter, source = source[4:].partition("\n---\n")
                if not delimiter:
                    raise ValueError(f"Unclosed YAML front matter in {path}")
                metadata = yaml.safe_load(header) or {}
            heading = re.match(r"^\s*# ([^\n]+)\s*", source)
            title = str(metadata.get("title") or (heading[1] if heading else path.stem))
            if heading:
                source = source[heading.end():]
            slug = metadata.get("slug")
            if slug and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                raise ValueError(f"Invalid slug in {path}")
            path_part = path.relative_to(directory).with_suffix(".html")
            if slug:
                path_part = path_part.with_name(f"{slug}.html")
            route = f"notes/{stage}/{path_part.as_posix()}"
            notes.append(Note(stage, path, route, title, source, int(metadata.get("order", 100)),
                              str(metadata.get("summary", ""))))
    if len({note.route.casefold() for note in notes}) != len(notes):
        raise ValueError("Duplicate note route")
    return sorted(notes, key=lambda note: (list(STAGE).index(note.stage), note.order, natural(note.route)))


def math_block(state, start, end, silent):
    line = state.src[state.bMarks[start] + state.tShift[start]:state.eMarks[start]].strip()
    if line == "$$":
        for closing in range(start + 1, end):
            raw = state.src[state.bMarks[closing] + state.tShift[closing]:state.eMarks[closing]]
            if raw.strip() == "$$":
                source = state.getLines(start + 1, closing, state.blkIndent, False).strip()
                break
        else:
            return False
    elif line.startswith("$$") and line.endswith("$$") and len(line) > 4:
        closing, source = start, line[2:-2].strip()
    else:
        return False
    if not silent:
        token = state.push("blog_math_block", "", 0)
        token.content = source
        state.line = closing + 1
    return True


def math_inline(state, silent):
    start = state.pos
    if state.src[start] != "$" or start + 1 >= state.posMax:
        return False
    if state.src[start + 1].isspace() or state.src[start + 1] == "$":
        return False
    match = re.match(r"\$((?:\\.|[^$\n\\])+?)\$(?!\d)", state.src[start:state.posMax])
    if not match or match[1][-1].isspace():
        return False
    if not silent:
        state.push("blog_math_inline", "", 0).content = match[1]
    state.pos += len(match[0])
    return True


def math_placeholder(display):
    def render(tokens, idx, options, env):
        index = len(MATH)
        MATH.append((tokens[idx].content, display))
        marker = f'<span data-math="{index}"></span>'
        return f'<div class="math-display">{marker}</div>\n' if display else marker
    return render


def safe_html(tokens, idx, options, env):
    raw = tokens[idx].content.strip()
    if not re.fullmatch(r"<img\s+[^<>]+/?>", raw, flags=re.I):
        return html.escape(raw)
    img = BeautifulSoup(raw, "html.parser").img
    src = img.get("src", "")
    if not src:
        return ""
    alt = img.get("alt") or PurePosixPath(src).stem
    width = img.get("width", "")
    size = f' width="{width}"' if width.isdecimal() else ""
    return f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}"{size}>'


def markdown():
    md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    md.block.ruler.before("fence", "blog_math_block", math_block, {"alt": ["paragraph"]})
    md.inline.ruler.before("escape", "blog_math_inline", math_inline)
    md.renderer.rules.update({
        "blog_math_block": math_placeholder(True),
        "blog_math_inline": math_placeholder(False),
        "html_inline": safe_html,
        "html_block": safe_html,
    })
    return md


def markdown_body(note, notes, assets, md):
    source = re.sub(r"(?m)^(\s*)!\[\[([^]\n]+)\]\](\s*)$",
                    lambda m: f"{m[1]}![{m[2]}](<{m[2]}>)" + m[3], note.body)
    doc = BeautifulSoup(md.render(source), "html.parser")
    for image in doc.find_all("img"):
        raw = image.get("src", "")
        parsed = urlsplit(raw)
        if parsed.scheme or parsed.netloc:
            raise ValueError(f"{note.source.name} uses a remote image. Put it in media/ and link locally.")
        key = unquote(parsed.path)
        asset = assets.get(key) or assets.get(PurePosixPath(key).name)
        if not asset:
            raise ValueError(f"Missing image {raw} in {note.source.name}")
        image["src"] = link(note.route, asset)
        image["loading"] = "lazy"
        image["decoding"] = "async"
    notes_by_path = {item.source.resolve(): item for item in notes}
    for anchor in doc.find_all("a", href=True):
        original = anchor["href"]
        parsed = urlsplit(original)
        relative = Path(unquote(parsed.path))
        if not parsed.scheme and not parsed.netloc and relative.suffix.lower() == ".md":
            target = notes_by_path.get((note.source.parent / relative).resolve())
            if target is None:
                candidates = [item for item in notes if item.source.name == relative.name]
                target = candidates[0] if len(candidates) == 1 else None
            if target is None:
                raise ValueError(f"Missing Markdown link {original} in {note.source.name}")
            anchor["href"] = link(note.route, target.route) + (f"#{parsed.fragment}" if parsed.fragment else "")
    toc = []
    seen = {}
    for heading in doc.find_all(re.compile(r"^h[1-6]$")):
        heading.name = f"h{max(2, int(heading.name[1]))}"
        label = heading.get_text(" ", strip=True)
        slug = re.sub(r"[^\w-]+", "-", label.lower()).strip("-") or "section"
        seen[slug] = seen.get(slug, 0) + 1
        heading["id"] = slug if seen[slug] == 1 else f"{slug}-{seen[slug]}"
        if heading.name in ("h2", "h3"):
            toc.append((heading["id"], label, heading.name == "h3"))
    for code in doc.select("pre > code"):
        code.parent["tabindex"] = "0"
    for table in doc.find_all("table"):
        table.wrap(doc.new_tag("div", attrs={"class": "table-scroll", "tabindex": "0"}))
    return str(doc), toc, doc.get_text(" ", strip=True)


def page_link(current, target, title, class_name=""):
    active = ' aria-current="page"' if current == target else ""
    classes = f' class="{class_name}"' if class_name else ""
    return f'<a href="{link(current, target)}"{active}{classes}>{html.escape(title)}</a>'


def catalog(current, groups, active_stage):
    pieces = []
    for stage, title, *_ in SECTIONS:
        heading = page_link(current, f"{stage}.html", title, "chapter-label")
        entries = groups[stage]
        if entries:
            expanded = " open" if stage == active_stage else ""
            notes = "".join(f"<li>{page_link(current, note.route, note.title)}</li>" for note in entries)
            pieces.append(f'<details{expanded}><summary>{heading}</summary><ul>{notes}</ul></details>')
        else:
            pieces.append(f'<div class="chapter-empty">{heading}</div>')
    return "".join(pieces)


def shell(route, title, main, active="", description="", sidebar="", toc=""):
    project_active = active == "projects"
    about_active = active == "about"
    active_class = " selected" if active and not project_active and not about_active else ""
    chapter_nav = f'<nav aria-label="学习目录">{sidebar}</nav>' if sidebar else ""
    layout = (
        f'<details class="mobile-contents"><summary>学习目录</summary>{chapter_nav}</details>'
        f'<div class="reading-layout"><aside class="sidebar"><p class="aside-title">学习目录</p>{chapter_nav}</aside>'
        f'<main id="main" class="reading-content">{main}</main><aside class="right-rail">{toc}</aside></div>'
    ) if sidebar else f'<main id="main">{main}</main>'
    safe_title = html.escape(TITLE if route == "index.html" else f"{title} · {TITLE}")
    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{html.escape(description or '一名 Java 后端开发者的 AI 学习笔记。', quote=True)}">
<title>{safe_title}</title>
<link rel="icon" sizes="any" href="{link(route, 'favicon.ico')}">
<link rel="icon" type="image/svg+xml" href="{link(route, 'favicon.svg')}">
<link rel="stylesheet" href="{link(route, 'site.css')}">
<script defer src="{link(route, 'site.js')}" data-index="{link(route, 'search-index.js')}" data-root="{link(route, 'index.html')}"></script>
</head>
<body><a class="skip" href="#main">跳到正文</a>
<header class="top"><div class="top-inner">{page_link(route, 'index.html', TITLE, 'brand')}
<nav class="primary" aria-label="主导航">{page_link(route, 'start.html', '学习路线', 'top-link' + active_class)}
{page_link(route, 'projects.html', '项目', 'top-link')}{page_link(route, 'about.html', '关于我', 'top-link')}</nav>
<button type="button" class="search-button" data-search aria-label="搜索笔记"><span class="glass" aria-hidden="true"></span><span>搜索</span><kbd>⌘ K</kbd></button></div></header>
{layout}
<footer class="footer"><div>{page_link(route, 'index.html', TITLE)}<span>个人学习笔记 · 持续更新</span></div></footer>
<dialog id="search-dialog" aria-labelledby="search-title">
<div class="search-dialog-inner"><div class="dialog-head"><h2 id="search-title">搜索笔记</h2><button type="button" data-close aria-label="关闭">×</button></div>
<label class="sr-only" for="query">关键词</label><input id="query" type="search" placeholder="搜索 NumPy、CNN、Agent…" autocomplete="off">
<p id="search-status" aria-live="polite"></p><ul id="search-results"></ul></div></dialog>
</body></html>
"""


def home(groups):
    main_route = "index.html"
    count = sum(map(len, groups.values()))
    first = groups["start"][0]
    steps = "".join(
        f'<li><span>{str(i).zfill(2)}</span>{page_link(main_route, stage + ".html", title)}</li>'
        for i, (stage, title, *_) in enumerate(SECTIONS[1:7], 1)
    )
    rows = []
    for index, (stage, title, description, *_) in enumerate(SECTIONS[1:], 1):
        total = len(groups[stage])
        label = f"{total} 篇笔记" if total else "学习计划"
        rows.append(f'<a class="route-row" href="{link(main_route, stage + ".html")}">'
                    f'<span class="route-number">{index:02d}</span><div><h3>{html.escape(title)}</h3>'
                    f'<p>{html.escape(description)}</p></div><span class="route-meta">{label}</span>'
                    '<span class="route-arrow" aria-hidden="true">↗</span></a>')
    return f"""
<section class="hero"><div class="hero-inner"><div class="hero-copy">
<p class="hero-eyebrow">个人学习手册</p><h1>从 Java<br>到 <em>AI</em></h1>
<p class="hero-intro">我是一名 Java 后端开发。这里记录我怎么补机器学习基础、读懂 Transformer，再把 RAG 和 Agent 做成能跑的应用。</p>
<div class="hero-actions">{page_link(main_route, first.route, "阅读路线与进度 →", "button")
}{page_link(main_route, "projects.html", "查看项目 ↗", "quiet-link")}</div>
</div><div class="hero-map"><p>阅读顺序</p><ol>{steps}</ol><div class="hero-count">已整理 <strong>{count}</strong> 篇笔记</div></div></div></section>
<section class="home-content" id="learning"><div class="home-section-head"><h2>学习目录</h2><p>从基础练习到应用项目，按阶段阅读。</p></div>
<div>{"".join(rows)}</div></section>"""


def note_cards(route, entries):
    cards = []
    for note in entries:
        extra = f"<p>{html.escape(note.summary)}</p>" if note.summary else ""
        cards.append(f'<a class="note-row" href="{link(route, note.route)}"><div>{html.escape(note.title)}{extra}</div><span aria-hidden="true">↗</span></a>')
    return "".join(cards)


def section_page(section, entries):
    stage, title, description, milestone, *sources = section
    route = f"{stage}.html"
    cards = note_cards(route, entries)
    state = cards or '<p class="empty-note">这一阶段的笔记会随学习进度更新。可以先看练习目标。</p>'
    resources = ""
    if sources:
        links = "".join(f'<li><a href="{html.escape(url, quote=True)}">{html.escape(label)}</a></li>' for label, url in sources[0])
        resources = f'<section class="resources"><h2>阅读资料</h2><ul>{links}</ul></section>'
    return f'<div class="crumb">{page_link(route, "index.html", "首页")} / 学习路线</div><h1>{html.escape(title)}</h1><p class="deck">{html.escape(description)}</p><div class="milestone"><strong>练习目标</strong><p>{html.escape(milestone)}</p></div><section class="section-notes"><h2>章节笔记</h2>{state}</section>{resources}'


def article_page(note, body, toc, prev, next_):
    route = note.route
    chapter = page_link(route, f"{note.stage}.html", STAGE[note.stage][1])
    toc_links = "".join(f'<li{" class=indent" if nested else ""}><a href="#{quote(anchor)}">{html.escape(label)}</a></li>'
                        for anchor, label, nested in toc)
    toc_html = f'<nav class="article-toc" aria-label="本页目录"><p class="aside-title">本页目录</p><ul>{toc_links}</ul></nav>' if toc else ""
    mobile_toc = (f'<details class="mobile-page-toc"><summary>本页目录</summary><ul>{toc_links}</ul></details>' if toc else "")
    pager = []
    for nearby, label in ((prev, "上一篇"), (next_, "下一篇")):
        if nearby:
            pager.append(f'<a href="{link(route, nearby.route)}"><small>{label}</small>{html.escape(nearby.title)}</a>')
        else:
            pager.append("<span></span>")
    content = f'<div class="crumb">{page_link(route, "index.html", "首页")} / {chapter}</div><h1>{html.escape(note.title)}</h1>{mobile_toc}<article class="prose">{body}</article><nav class="pagination" aria-label="上一篇和下一篇">{"".join(pager)}</nav>'
    return content, toc_html


def standalone(route, title, source, md):
    return shell(route, title, f'<section class="standalone"><div class="crumb">{page_link(route, "index.html", "首页")}</div><h1>{html.escape(title)}</h1><div class="prose">{md.render(source)}</div></section>', active=route.removesuffix(".html"))


def render_site():
    MATH.clear()
    WARNINGS.clear()
    notes = read_notes()
    groups = {stage: [note for note in notes if note.stage == stage] for stage in STAGE}
    if not groups["start"]:
        raise ValueError("Add a roadmap note to content/start/")
    assets = {}
    files = {}
    for path in sorted((ROOT / "media").rglob("*")):
        if path.is_file() and path.suffix.lower() in IMAGE_TYPES:
            relative = path.relative_to(ROOT / "media").as_posix()
            route = f"media/{relative}"
            if path.name in assets and assets[path.name] != route:
                raise ValueError(f"Duplicate image name {path.name}")
            assets[relative] = assets[path.name] = route
            files[route] = path.read_bytes()

    files["index.html"] = shell("index.html", TITLE, home(groups))
    md = markdown()
    index = []
    for section in SECTIONS:
        stage, title, description, *_ = section
        route = f"{stage}.html"
        files[route] = shell(route, title, section_page(section, groups[stage]), stage, description, catalog(route, groups, stage))
        index.append([quote(route), title, "学习路线", description])
    for i, note in enumerate(notes):
        page, toc, searchable = markdown_body(note, notes, assets, md)
        main, on_page = article_page(note, page, toc, notes[i - 1] if i else None,
                                     notes[i + 1] if i + 1 < len(notes) else None)
        files[note.route] = shell(note.route, note.title, main, note.stage, note.summary or searchable[:120],
                                  catalog(note.route, groups, note.stage), on_page)
        index.append([quote(note.route, safe="/"), note.title, STAGE[note.stage][1], searchable])
    for route, title in (("projects.html", "项目"), ("about.html", "关于我")):
        source = (ROOT / "pages" / route.replace(".html", ".md")).read_text(encoding="utf-8")
        files[route] = standalone(route, title, source, md)
        index.append([route, title, TITLE, source])

    if MATH:
        rendered = json.loads(subprocess.run(["node", "render-math.mjs"], cwd=ROOT, check=True, text=True,
                                              input=json.dumps(MATH, ensure_ascii=False), capture_output=True).stdout)
        for route, data in list(files.items()):
            if not isinstance(data, str):
                continue
            def substitute(match):
                index = int(match[1])
                if rendered[index] is not None:
                    return rendered[index]
                WARNINGS.append((route, MATH[index][0]))
                return f'<code class="math-source">{html.escape(MATH[index][0])}</code>'
            files[route] = FORMULA.sub(substitute, data)

    files["search-index.js"] = "window.BLOG_INDEX = " + json.dumps(index, ensure_ascii=False, separators=(",", ":")) + ";\n"
    for name in ("site.css", "site.js", "favicon.ico", "favicon.svg"):
        files[name] = (ROOT / "assets" / name).read_bytes()
    return {name: data.encode("utf-8") if isinstance(data, str) else data for name, data in files.items()}


def main():
    parser = argparse.ArgumentParser(description="Build the Java-to-AI blog")
    parser.add_argument("--archive", type=Path, help="Write the handoff ZIP with source and the built website")
    args = parser.parse_args()
    files = render_site()
    if args.archive:
        source_dirs = ("assets", "content", "media", "pages", ".github")
        source_files = ("build.py", "render-math.mjs", "README.md", "site.json", "requirements.txt",
                        "package.json", ".gitignore")
        with ZipFile(args.archive, "w", ZIP_DEFLATED, compresslevel=6) as archive:
            for name in source_files:
                archive.write(ROOT / name, name)
            for directory in source_dirs:
                for path in sorted((ROOT / directory).rglob("*")):
                    if path.is_file() and path.name != ".DS_Store":
                        archive.write(path, path.relative_to(ROOT).as_posix())
            for name, payload in files.items():
                archive.writestr(f"dist/{name}", payload)
    else:
        output = ROOT / "dist"
        if output.exists():
            shutil.rmtree(output)
        for name, payload in files.items():
            path = output / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
    print(f"Built {len(files)} files, {len(MATH)} math expressions")
    for route, formula in WARNINGS:
        print(f"Math source preserved in {route}: {formula.strip()[:120]}")


if __name__ == "__main__":
    main()

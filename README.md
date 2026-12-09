# 从 Java 到 AI

这是继彬的个人学习博客。`content/` 里的笔记和 `site.json` 里的路线配置是内容源，`dist/` 是生成后的网站。

## 打开网站

解压后打开 `dist/index.html`。导航、正文、配图、公式和搜索可离线使用。笔记里的外部学习资料需联网。

也可以从项目根目录运行 `python3 -m http.server 8000 --directory dist`，打开 `http://127.0.0.1:8000/`。

## 交给 Dot 后怎么更新

1. 要改内容，编辑 `content/阶段目录/*.md`。已有 Markdown 文件可继续直接编辑。新笔记放到对应阶段。公开前检查工作资料和聊天截图中可识别的内部内容。
2. 可在 Markdown 文首写 YAML，以 `---` 开始和结束。字段是 `title`、`summary`、`order`（越小越靠前）和 `slug`（可选的小写英文短横线 URL）。已发布的 `slug` 尽量保持稳定。没有 `slug` 时，网址从文件名生成。
3. 配图放在 `media/`，在 Markdown 里写 `![图注](文件名.png)`。支持 Obsidian 的 `![[文件名.png]]` 和原笔记的 `<img>`。图片和公式在构建时本地化。目录、阅读顺序和搜索自动更新。
4. 更新进度时，改 `content/start/progress.md`。面试题集中在 `content/start/interview.md`，章节里也可有自己的自测题。新建 `content/小写英文栏目名/` 并放入 Markdown，构建会自动发现。新栏目默认按目录名显示并追加在配置栏目后；只有需要定制名称、介绍或顺序时，才编辑 `site.json` 的 `sections`。栏目名允许小写英文、数字和短横线，不能使用 `index`、`about` 或 `projects`。
5. 重新构建后查看首页、改过的文章、目录、搜索与手机尺寸。`dist/` 会重建，网站样式和交互分别维护在 `assets/site.css` 与 `assets/site.js`。

构建需要 Python 3.11+ 与 Node.js 22+。首次设置时从项目根目录运行：

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm install --ignore-scripts --no-audit --no-fund
python build.py
```

`python build.py --archive java-to-ai-blog.zip` 可重新生成包含源码与预览的交接包。

## 资料范围

原始知识库里与学习路线相关的笔记按阶段纳入。Transformer 两张图依据对话里的问题和文中的示例重绘。历史对话的原始截图暂缺，后续拿到原图后可直接放入 `media/` 并修改对应 Markdown 的图片引用。

## GitHub Pages 发布

本仓库为静态站点，发布源为 `main` 分支的 `/docs`。更新笔记后运行 `python build.py`，再将新生成的 `dist/` 同步到 `docs/` 并一起提交，确保保留 `docs/.nojekyll`。不要只修改公开目录的 HTML。

## 中国大陆阅读

- GitHub Pages 可以作为博客主站。`github.io` 在中国大陆的访问情况取决于地区和运营商，正式分享前用实际访问环境验证。
- Gitee Pages 和 Pages Pro 已下线。Gitee 可用于存放代码和直接阅读仓库里的 Markdown。
- 需要更稳定的大陆阅读入口时，可用同一份 `dist/` 部署腾讯云 EdgeOne Pages 中国大陆可用区，并绑定已备案域名。GitHub 仍可作为代码源。暂时没有备案时，中国香港静态托管可以作为候选，先从大陆网络实际测速。
- [GitHub Pages 发布配置](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) · [Gitee 帮助中心](https://gitee.com/help.com) · [EdgeOne Pages 部署文档](https://edgeone.cloud.tencent.com/pages/document/162936836982489088)

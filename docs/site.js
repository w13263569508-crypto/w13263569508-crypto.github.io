(() => {
  const script = document.currentScript;
  const dialog = document.querySelector("#search-dialog");
  const searchButton = document.querySelector("[data-search]");
  const query = document.querySelector("#query");
  const results = document.querySelector("#search-results");
  const status = document.querySelector("#search-status");
  const root = new URL(script.dataset.root, document.baseURI);
  let indexPromise;
  let revision = 0;

  function getIndex() {
    if (!indexPromise) {
      indexPromise = new Promise((resolve, reject) => {
        const loader = document.createElement("script");
        loader.src = script.dataset.index;
        loader.onload = () => resolve(window.BLOG_INDEX ?? []);
        loader.onerror = () => {
          loader.remove();
          reject(new Error("Search index unavailable"));
        };
        document.head.append(loader);
      }).catch((error) => {
        indexPromise = undefined;
        throw error;
      });
    }
    return indexPromise;
  }

  function open() {
    if (dialog.open) return;
    dialog.showModal();
    query.focus();
    query.select();
    getIndex().catch(() => {});
  }

  async function search() {
    const request = ++revision;
    const words = query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    results.replaceChildren();
    if (!words.length) {
      status.textContent = "输入关键词，搜索标题和正文。";
      return;
    }

    status.textContent = "正在搜索…";
    let entries;
    try {
      entries = await getIndex();
    } catch {
      if (request === revision) status.textContent = "搜索索引加载失败，请再试一次。";
      return;
    }
    if (request !== revision) return;

    const matches = entries.map(([url, title, category, body]) => {
      const name = title.toLowerCase();
      const section = category.toLowerCase();
      const content = body.toLowerCase();
      let score = 0;
      for (const word of words) {
        if (name.includes(word)) score += 5;
        else if (section.includes(word)) score += 3;
        else if (content.includes(word)) score += 1;
        else return null;
      }
      const start = Math.max(0, content.indexOf(words[0]) - 22);
      return { url, title, category, snippet: body.slice(start, start + 108), score };
    }).filter(Boolean).sort((a, b) => b.score - a.score);

    status.textContent = matches.length ? "找到 " + matches.length + " 条" : "没有找到相关笔记。";
    for (const { url, title, category, snippet } of matches.slice(0, 14)) {
      const row = document.createElement("li");
      const anchor = document.createElement("a");
      const label = document.createElement("small");
      const preview = document.createElement("span");
      anchor.href = new URL(url, root);
      anchor.textContent = title;
      label.textContent = category;
      preview.textContent = snippet;
      anchor.append(label, preview);
      row.append(anchor);
      results.append(row);
    }
  }

  searchButton.addEventListener("click", open);
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  query.addEventListener("input", search);
  dialog.addEventListener("close", () => searchButton.focus());
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      open();
    }
  });
  search();
})();

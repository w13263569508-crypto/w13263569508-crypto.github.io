import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const modulePath = process.env.BLOG_KATEX_MODULE;
const { default: katex } = await import(modulePath ? pathToFileURL(modulePath) : "katex");
const expressions = JSON.parse(readFileSync(0, "utf8"));
const rendered = expressions.map(([source, displayMode]) => {
  try {
    return katex.renderToString(source, { output: "mathml", displayMode, trust: false });
  } catch {
    return null;
  }
});
process.stdout.write(JSON.stringify(rendered));

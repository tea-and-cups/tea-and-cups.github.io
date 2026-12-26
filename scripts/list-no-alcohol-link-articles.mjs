// お酒へのリンクを出さない記事（公開中）の一覧を出す（D-0360・読み取りのみ）。
// 判定は src/data/no-alcohol-links.ts の noAlcoholLinkReason()（テンプレートと同じ関数）。
//
// 使い方: node site/scripts/list-no-alcohol-link-articles.mjs
// 終了コード: 0=正常 / 1=指定の記事が公開中の記事に無い（slug の書き間違い・取り下げ）

import { readFileSync, readdirSync } from 'node:fs';
import { NO_ALCOHOL_LINK_SLUGS, noAlcoholLinkReason } from '../src/data/no-alcohol-links.ts';

const postsDir = new URL('../src/content/posts/', import.meta.url);
const posts = readdirSync(postsDir)
  .filter((name) => name.endsWith('.md'))
  .map((name) => {
    const front = /^---\r?\n([\s\S]*?)\r?\n---/.exec(readFileSync(new URL(name, postsDir), 'utf-8'))?.[1] ?? '';
    const field = (key) =>
      (new RegExp(`^${key}:[ \\t]*(.*)$`, 'm').exec(front)?.[1] ?? '').trim().replace(/^(['"])(.*)\1$/, '$2');
    return { slug: field('slug'), title: field('title'), description: field('description'), status: field('status') };
  })
  .filter((post) => post.status === 'published');

const hits = posts.map((post) => ({ ...post, reason: noAlcoholLinkReason(post) })).filter((post) => post.reason);
const listed = hits.filter((post) => NO_ALCOHOL_LINK_SLUGS.includes(post.slug));
const auto = hits.filter((post) => !NO_ALCOHOL_LINK_SLUGS.includes(post.slug));

console.log(`公開中 ${posts.length}本のうち ${hits.length}本`);
console.log(`指定の記事 ${listed.length}本`);
for (const post of listed) console.log(`  ${post.slug}  ${post.title}`);
console.log(`自動で対象になった記事 ${auto.length}本`);
for (const post of auto) console.log(`  ${post.slug}  ${post.title}（${post.reason}）`);

const missing = NO_ALCOHOL_LINK_SLUGS.filter((slug) => !posts.some((post) => post.slug === slug));
if (missing.length > 0) {
  console.log(`[NG] 公開中の記事に無い指定の slug: ${missing.join(', ')}`);
  process.exitCode = 1;
}

import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';
import { rehypeHeadingIds } from '@astrojs/markdown-remark';
import remarkCjkFriendly from 'remark-cjk-friendly/parseOnly';
import rehypeAffiliateLinks from './src/plugins/rehype-affiliate-links.mjs';
import rehypeToc from './src/plugins/rehype-toc.mjs';
import rehypeTableLabels from './src/plugins/rehype-table-labels.mjs';

// 将来カスタムドメイン導入時はここを変えるだけ（記事側のURL・画像パスは変更不要）。
export default defineConfig({
  site: 'https://kohaku-jikan.com',
  trailingSlash: 'always',
  integrations: [sitemap()],
  markdown: {
    // 日本語の太字（**「…」**の、**…。**この など、記号の内側がかっこ・句読点で外側に文字が続く形）も太字にする（D-0365）。
    // 公開前チェック（check-article-portability.py が呼ぶ scripts/render-markdown.mjs）も、この markdown の設定を読む。
    remarkPlugins: [remarkCjkFriendly],
    // アフィリエイトリンクへの rel/target 付与・目次の自動生成・表のスマホ用ラベル付与
    // （Markdown本文は純Markdownのまま）。
    // rehypeHeadingIds を先頭に置くのは、目次が見出しIDを必要とするため（Astro標準の生成規則のまま）。
    rehypePlugins: [rehypeHeadingIds, rehypeAffiliateLinks, rehypeToc, rehypeTableLabels],
  },
});

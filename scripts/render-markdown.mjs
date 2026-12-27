// Markdown の本文を、サイトと同じ設定（astro.config.mjs の markdown）で HTML に変換する（D-0365・読み取りのみ）。
// check-article-portability.py が、画面に出る形で検査するために呼ぶ。変換の決まりを Python 側で作り直さないためのもの。
//
// 使い方: 標準入力に JSON の配列 [{ "id": "…", "body": "…" }]、標準出力に JSON { "<id>": "<html>" }
// 終了コード: 0=正常 / 1=変換できない（部品が無い・入力の形が違うなど）

import { readFileSync } from 'node:fs';
import { createMarkdownProcessor } from '@astrojs/markdown-remark';
import config from '../astro.config.mjs';

const items = JSON.parse(readFileSync(0, 'utf-8'));
// コードの色付けは検査に関係がなく、読み込みに時間がかかるため切る
const processor = await createMarkdownProcessor({ ...config.markdown, syntaxHighlight: false });
const out = {};
for (const { id, body } of items) out[id] = (await processor.render(body)).code;
process.stdout.write(JSON.stringify(out));

// 飲みものの定義（D-0358）。記事の frontmatter の drink はここにある slug だけを許可する。無記入は DEFAULT_DRINK。
// 飲みものの追加は「扱うジャンルの追加」に当たるため、オーナー承認＋decisions.md 記録が必要。
// 足すときは、DRINK_SLUGS と DRINKS に1件ずつ、専用カテゴリを categories.ts に足す。
// このファイルは scripts/drinks_lib.py も文字列として読む（公開前の検査と、ピン・投稿・動画の停止に使う・D-0359）。
// 配列と値はこの書き方のまま保ち、DRINKS の1件の中に { } を入れ子にしない（読めないと検査と投稿が止まる）。

export const DRINK_SLUGS = ['tea', 'whisky'] as const;
export const DEFAULT_DRINK = 'tea';

// どの飲みものの記事でも使えるカテゴリ
export const COMMON_CATEGORIES = ['gift', 'seasons'];

// categories: その飲みものの記事だけが使えるカテゴリ
// launched:   公開を始めているか。false の飲みものの記事は publish-article.py が新規公開を止める。
//             ウイスキーは、見た目のリニューアル（段4）の最後に true へ変えると公開できる
// isAlcohol:  お酒かどうか。true の飲みものは、記事とカテゴリページに注意表示が出て（AlcoholNotice.astro）、
//             公開前に表現の検査がかかる（scripts/check-alcohol-article.py・D-0360）
// pinEnabled: ピン・X・Threads・動画に出すかどうか。false の飲みものの記事は、ピン無しで公開し、どの投稿にも流さない
// nameWords:  その飲みものを指す語（英字は大文字・小文字を区別しない）。飲みものの付け忘れの検査と、pinEnabled が false の
//             飲みものの名前がピン・X の投稿文に出たときの停止に使う（D-0360）。紅茶の文にも出る「モルト」は入れない。
//             見なくてよい飲みものは空にする
// image（写真）・entry（入口の記事の slug）: 見た目のリニューアル（段4）で使う。決まるまで null
export const DRINKS = [
  {
    slug: 'tea',
    name: '紅茶',
    color: '#98401a',
    image: null,
    entry: null,
    categories: ['tea-leaves', 'how-to', 'teaware', 'care'],
    launched: true,
    isAlcohol: false,
    nameWords: [],
    pinEnabled: true,
  },
  {
    slug: 'whisky',
    name: 'ウイスキー',
    color: '#c47a24',
    image: null,
    entry: null,
    categories: ['whisky-types', 'whisky-drinking', 'whisky-glass'],
    launched: false,
    isAlcohol: true,
    nameWords: ['ウイスキー', 'ウィスキー', 'ウヰスキー', 'ハイボール', 'スコッチ', 'バーボン', 'シングルモルト',
      'whisky', 'whiskey', 'highball', 'scotch', 'bourbon'],
    pinEnabled: false,
  },
];

export function getDrink(slug) {
  return DRINKS.find((d) => d.slug === slug);
}

// 飲みものとカテゴリの食い違いを文で返す（正しければ null）。content.config.ts がビルドを止めるのに使う。
export function drinkCategoryError(drinkSlug, categorySlug) {
  const drink = getDrink(drinkSlug);
  if (!drink) return `drink が drinks.ts にありません: ${drinkSlug}`;
  const allowed = [...drink.categories, ...COMMON_CATEGORIES];
  if (allowed.includes(categorySlug)) return null;
  return `drink と category が食い違っています: drink=${drinkSlug}（無記入は ${DEFAULT_DRINK}）では category=${categorySlug} を使えません（使えるのは ${allowed.join('・')}）`;
}

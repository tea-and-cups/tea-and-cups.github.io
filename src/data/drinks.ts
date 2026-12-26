// 飲みものの定義（D-0358）。記事の frontmatter の drink はここにある slug だけを許可する。無記入は DEFAULT_DRINK。
// 飲みものの追加は「扱うジャンルの追加」に当たるため、オーナー承認＋decisions.md 記録が必要。
// 足すときは、DRINK_SLUGS と DRINKS に1件ずつ、専用カテゴリを categories.ts に足す。
// DRINK_SLUGS は scripts/check-article-portability.py が文字列として読む（1行の配列のまま保つ）。

export const DRINK_SLUGS = ['tea', 'whisky'] as const;
export const DEFAULT_DRINK = 'tea';

// どの飲みものの記事でも使えるカテゴリ
export const COMMON_CATEGORIES = ['gift', 'seasons'];

// categories: その飲みものの記事だけが使えるカテゴリ
// isAlcohol:  お酒かどうか
// pinEnabled: ピンを出すかどうか（まだどの処理からも読んでいない。段2で使う）
// image（写真）・entry（入口の記事の slug）: 見た目のリニューアル（段4）で使う。決まるまで null
export const DRINKS = [
  {
    slug: 'tea',
    name: '紅茶',
    color: '#98401a',
    image: null,
    entry: null,
    categories: ['tea-leaves', 'how-to', 'teaware', 'care'],
    isAlcohol: false,
    pinEnabled: true,
  },
  {
    slug: 'whisky',
    name: 'ウイスキー',
    color: '#c47a24',
    image: null,
    entry: null,
    categories: ['whisky-types', 'whisky-drinking', 'whisky-glass'],
    isAlcohol: true,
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

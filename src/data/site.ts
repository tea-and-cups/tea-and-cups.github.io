// 公開中の記事と飲みものを1か所で数える（横展開の段4）。
// ページ・メニュー・フッター・カード・一覧は、必ずここの関数を通して記事と飲みものを取る。
//   - 公開中の記事＝status が published で、飲みものの launched が true のもの
//   - 公開中の飲みもの＝launched が true で、公開中の記事が1本以上あるもの（並びは drinks.ts の順）
// launched を false に戻すと、その飲みもののページ・記事・リンクがすべて消える。
import { getCollection } from 'astro:content';
import { COMMON_CATEGORIES, DRINKS, getDrink } from './drinks';
import { CATEGORIES, categoryPath } from './categories';
import { categoryEntryToday, isMonthDayInPeriod } from './editorial';
import { compareByDateDescThenSlugAsc } from './pagination';

export async function getPublishedPosts() {
  const posts = await getCollection('posts', (p) => p.data.status === 'published' && getDrink(p.data.drink).launched);
  return [...posts].sort(compareByDateDescThenSlugAsc);
}

export function drinkPath(slug) {
  return `/${slug}/`;
}

export function activeDrinks(posts) {
  return DRINKS.filter((d) => d.launched && posts.some((p) => p.data.drink === d.slug));
}

// リンクを出してよい飲みもの。hideAlcohol のページ（no-alcohol-links.ts）では、お酒を最初から除く。
export function visibleDrinks(posts, hideAlcohol = false) {
  return activeDrinks(posts).filter((d) => !(hideAlcohol && d.isAlcohol));
}

// 飲みものの専用カテゴリのうち、公開中の記事があるもの
export function drinkThemes(drink) {
  return CATEGORIES.filter((c) => drink.categories.includes(c.slug));
}

// 飲みものをまたぐカテゴリ（ギフト、行事・季節）のうち、公開中の記事があるもの
export function commonThemes() {
  return CATEGORIES.filter((c) => COMMON_CATEGORIES.includes(c.slug));
}

// カテゴリに公開中の記事がある飲みもの（drinks.ts の順）
export function drinksInCategory(posts, categorySlug) {
  return activeDrinks(posts.filter((p) => p.data.category === categorySlug));
}

// 専用カテゴリの持ち主の飲みもの（ギフト、行事・季節は undefined）
export function categoryOwner(categorySlug) {
  return DRINKS.find((d) => d.categories.includes(categorySlug));
}

// 「はじめる」の記事（drinks.ts の entry）。3本そろわなければ空にし、欄ごと出さない。
export function drinkEntry(drink, posts) {
  const slugs = drink.entry ?? [];
  if (slugs.length === 0) return [];
  const items = slugs.map((slug, i) => {
    const post = posts.find((p) => p.data.slug === slug && p.data.drink === drink.slug);
    return post && { post, label: drink.entryLabels?.[i] ?? post.data.title, note: drink.entryNotes?.[i] ?? post.data.description };
  });
  if (items.length !== 3 || items.some((x) => !x)) {
    console.warn(`[drinks] ${drink.slug} の entry が公開中の記事3本ではないため、「はじめる」の欄を出しません`);
    return [];
  }
  return items;
}

// 季節の案内（drinks.ts の season〜）。設定が無い・期間外・行き先の記事が公開中でないときは null。
export function drinkSeason(drink, posts) {
  if (!drink.seasonPost || !isMonthDayInPeriod(categoryEntryToday(), drink.seasonFrom, drink.seasonTo)) return null;
  if (!posts.some((p) => p.data.slug === drink.seasonPost)) return null;
  return { title: drink.seasonTitle, text: drink.seasonText, label: drink.seasonLabel, href: `/posts/${drink.seasonPost}/` };
}

// 「紅茶とウイスキー」「紅茶・ウイスキー・コーヒー」
export function joinNames(drinks) {
  return drinks.map((d) => d.name).join(drinks.length === 2 ? 'と' : '・');
}

// サイト全体の説明に使う言い回し。飲みものが1つならその飲みものの文、2つ以上なら名前を並べた文にする。
export function siteWording(drinks) {
  if (drinks.length === 1) {
    const [d] = drinks;
    return {
      title: d.siteTitle,
      description: d.siteDescription,
      scope: d.scope,
      items: d.scopeItems,
      aboutTopics: d.aboutTopics,
      aboutPurpose: d.aboutPurpose,
      english: d.englishScope,
      homeIntro: `${d.name}の入口`,
    };
  }
  const names = joinNames(drinks);
  const english = drinks.map((d) => d.en);
  return {
    title: `${names}を、産地と飲み方と器から選ぶ`,
    description: `${names}を「なんとなく」から「自分で選べる一杯」へ。産地・飲み方・器の違いを、はじめての人にもわかる順番で紹介します。`,
    scope: `${names}、それぞれの器`,
    items: '飲みもの・器',
    aboutTopics: '産地や種類の違い、いれ方や飲み方、カップやグラスの選び方',
    aboutPurpose: '日々の一杯',
    english: `${english.slice(0, -1).join(', ')} and ${english.at(-1)}, and the cups and glasses they are served in`,
    homeIntro: '飲みものの入口',
  };
}

// カテゴリの説明と title・description。2つ以上の飲みものの記事が入ったカテゴリだけ、名前を並べた文に替える。
export function categoryWording(category, drinks) {
  const fill = (text) => text?.replaceAll('{drinks}', joinNames(drinks));
  const multi = drinks.length >= 2;
  const description = (multi && fill(category.multiDescription)) || category.description;
  return {
    description,
    seoTitle: (multi && fill(category.multiSeoTitle)) || category.seoTitle || category.name,
    seoDescription: (multi ? fill(category.multiSeoDescription) : category.seoDescription) || description,
  };
}

// パンくずの「ホーム」と記事の間。専用カテゴリの記事は 飲みもの→カテゴリ、ギフトと行事・季節の記事はカテゴリだけ。
export function categoryTrail(category, drink) {
  return [
    ...(drink.categories.includes(category.slug) ? [{ label: drink.name, href: drinkPath(drink.slug) }] : []),
    { label: category.name, href: categoryPath(category.slug) },
  ];
}

// 飲みものの色の帯に重ねる文字の色。明るい字と暗い字のうち、コントラストが高いほうを選ぶ。
export function textOn(color) {
  const luminance = (hex) => {
    const [r, g, b] = [1, 3, 5]
      .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const base = luminance(color);
  const contrast = (hex) => (Math.max(luminance(hex), base) + 0.05) / (Math.min(luminance(hex), base) + 0.05);
  const [light, dark] = ['#fff8ec', '#24150b'];
  return contrast(light) >= contrast(dark) ? light : dark;
}

export function drinkStyle(drink) {
  return `--drink:${drink.color};--drink-on:${textOn(drink.color)}`;
}

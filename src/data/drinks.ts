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
//
// ここから下は見た目の設定（段4）。飲みものを足すと、トップのカード・メニュー・/{slug}/ のページ・フッターが
// ここの値から組み立てられる（components/DrinkCards.astro・pages/[drink]/index.astro・data/site.ts）。
// null か省略なら、その欄を出さないか、名前から作った文を使う。
// en:          「このサイトについて」の英文で使う名前
// color:       帯・印・ボタンの色（#rrggbb の6桁）。重ねる文字の色は自動で決まる
// image:       トップのカードと /{slug}/ の写真。imageFocus は切り出しの中心（object-position）。null なら無地
// video:       /{slug}/ の写真の上で一度だけ再生する動画（始まりの絵を image とそろえる）
// cardText:    カードの説明1行（公開中の飲みものが4つ以上のときは出ない）
// lead・ctaLabel・pageTitle・pageDescription: /{slug}/ の説明・ボタン・title・description
// entry:       「はじめる」の記事の slug（ちょうど3本。1本でも公開中でなければ欄ごと出ない）
//              entryLabels・entryNotes は短い題と一言（同じ順。省略すると記事の title・description）
// season〜:    季節の案内。seasonPost（行き先の記事の slug）が公開中で、seasonFrom〜seasonTo（MM-DD）の間だけ出る。
//              ほかに seasonTitle・seasonText・seasonLabel（ボタン）
// siteTitle〜englishScope: 公開中の飲みものがこれ1つのときの、サイト全体の言い回し
export const DRINKS = [
  {
    slug: 'tea',
    name: '紅茶',
    en: 'tea',
    color: '#98401a',
    image: '/hero/landscape/frame_01.webp',
    imageAlt: '白いカップに紅茶を注ぐところ',
    imageFocus: '76% 60%',
    video: '/hero/hero-landscape.mp4',
    cardText: '産地、淹れ方、カップ',
    lead: 'なんとなく、で飲んでいた紅茶に。産地と、淹れ方と、カップの選び方をまとめています。',
    ctaLabel: 'はじめての一杯を選ぶ',
    pageTitle: '紅茶の選び方｜産地・淹れ方・ティーカップ',
    pageDescription: '紅茶をはじめる人のための入口です。最初に読む3本と、茶葉と産地・淹れ方・器・お手入れのテーマ別の記事をまとめました。',
    entry: ['koucha-kihon-no-irekata', 'sekai-sandai-koucha-towa', 'bone-china-jiki-touki-chigai'],
    entryLabels: ['紅茶の淹れ方｜3つの基本と手順', '世界三大紅茶の違いと選び方', 'ティーカップの素材の基礎知識'],
    entryNotes: ['まず、いつもの茶葉で一杯を淹れてみる。', '産地の名前と、香りの違いを結びつける。', '茶葉が決まってから、器を選ぶ。'],
    seasonPost: null,
    siteTitle: '紅茶とティーカップの静かな時間',
    siteDescription: '紅茶を「なんとなく」から「自分で選べる一杯」へ。産地・淹れ方・器の違いを、はじめての人にもわかる順番で紹介します。',
    scope: '紅茶とティーカップ',
    scopeItems: '茶葉・茶器',
    aboutTopics: '水出し紅茶のいれ方やアイスティー、ティーカップ・茶器の選び方',
    aboutPurpose: '日々のティータイム',
    englishScope: 'tea and teacups',
    categories: ['tea-leaves', 'how-to', 'teaware', 'care'],
    launched: true,
    isAlcohol: false,
    nameWords: [],
    pinEnabled: true,
  },
  {
    slug: 'whisky',
    name: 'ウイスキー',
    en: 'whisky',
    color: '#c47a24',
    image: '/images/drinks/whisky.webp',
    imageAlt: '氷の入ったウイスキーのグラス',
    imageFocus: '50% 60%',
    video: null,
    cardText: '種類、割り方、グラス',
    lead: 'ラベルの言葉がわかると、棚の前で迷わなくなる。種類と、割り方と、グラスの選び方をまとめています。',
    ctaLabel: 'はじめての一本を選ぶ',
    pageTitle: 'ウイスキーの選び方｜種類・割り方・グラス',
    pageDescription: 'ウイスキーをはじめる人のための入口です。種類と産地、飲み方・割り方、グラスと道具の記事をまとめました。お酒は20歳になってから。',
    entry: ['whisky-malt-grain-blended-chigai', 'whisky-warikata-wariai-meyasu', 'whisky-glass-katachi-erabikata'],
    entryLabels: ['モルト・グレーン・ブレンデッドの違い', '割り方と割合の目安', 'グラスの形と選び方'],
    entryNotes: ['まず、ラベルの言葉の意味を知る。', 'ハイボール・水割り・ロックの量を決める。', '飲み方が決まってから、グラスを選ぶ。'],
    seasonPost: null,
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

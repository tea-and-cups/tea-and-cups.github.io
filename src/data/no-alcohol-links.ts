// お酒の記事・お酒のページへのリンクを出さない記事の判定（D-0360）。
// 若い読者や、妊娠中・授乳中の人に向けた記事を見分ける。テンプレートは noAlcoholLinkReason() だけを使う。
// 対象の一覧は node site/scripts/list-no-alcohol-link-articles.mjs で出せる（同じ関数を呼ぶ）。
// 対象の記事のページでは、メニュー・フッター・新着・関連記事・ほかの飲みものへのリンクに、お酒の項目を最初から出力しない
// （BaseLayout.astro の hideAlcohol と site.ts の visibleDrinks）。お酒の記事そのものには使わない。

// 必ず対象にする記事
export const NO_ALCOHOL_LINK_SLUGS = [
  'juken-sashiire-koucha-caffeine-less',
  'shichigosan-uchiiwai-koucha-gift',
  'seijin-no-hi-teacup-gift-erabikata',
  'halloween-ouchi-ochakai-noncaffeine',
  'setsubun-koucha-fukumame-ehomaki',
  'koucha-caffeine-ryou-qa',
];

// title か description にあれば対象にする語（本文だけにある記事は対象にしない）
export const NO_ALCOHOL_LINK_WORDS = [
  '受験', '七五三', '成人の日', '子ども', '子供', 'こども', 'キッズ', '赤ちゃん', '学生', '入学', '卒業', '妊娠', '授乳',
  '出産', '母乳', 'ひな祭り', '桃の節句',
];

// リンクを出さない記事なら理由の文、出してよい記事なら null を返す。引数は記事の frontmatter（post.data）。
export function noAlcoholLinkReason({ slug, title, description }) {
  if (NO_ALCOHOL_LINK_SLUGS.includes(slug)) return '指定の記事';
  const words = NO_ALCOHOL_LINK_WORDS.filter((w) => title.includes(w) || description.includes(w));
  return words.length > 0 ? `title・description の語: ${words.join('・')}` : null;
}

import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';
import { CATEGORY_SLUGS } from './data/categories';
import { DEFAULT_DRINK, DRINK_SLUGS, drinkCategoryError } from './data/drinks';

// 可搬性規約: frontmatterは汎用9項目と、任意の drink のみ（decisions.md D-0005 / D-0020でcategory追加 / D-0358でdrink追加）。
// Astro固有キーを増やさないこと。
const posts = defineCollection({
  loader: glob({ pattern: '**/[^_]*.md', base: './src/content/posts' }),
  schema: z.object({
    title: z.string(),
    slug: z.string().regex(/^[a-z0-9-]+$/, 'slugは英小文字・数字・ハイフンのみ'),
    date: z.coerce.date(),
    updated: z.coerce.date(),
    description: z.string().max(160),
    tags: z.array(z.string()),
    hero: z.string(),
    status: z.enum(['draft', 'published']),
    // 1記事1カテゴリ。値は src/data/categories.ts の定義に限る
    category: z.enum(CATEGORY_SLUGS),
    // 飲みもの（任意）。値は src/data/drinks.ts の定義に限り、無記入は紅茶
    drink: z.enum(DRINK_SLUGS).default(DEFAULT_DRINK),
  }).superRefine((data, ctx) => {
    // 飲みものと専用カテゴリの食い違いは、記事名つきのエラーでビルドを止める
    const message = drinkCategoryError(data.drink, data.category);
    if (message) ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['drink'], message });
  }),
});

export const collections = { posts };

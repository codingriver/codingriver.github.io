import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';
import { i18nLoader } from '@astrojs/starlight/loaders';
import { docsSchema, i18nSchema } from '@astrojs/starlight/schema';
import { docSlug } from '../site/paths.mjs';

export const collections = {
  i18n: defineCollection({ loader: i18nLoader(), schema: i18nSchema() }),
  docs: defineCollection({
    loader: glob({
      base: './docs',
      pattern: ['index.md', 'tags/index.md', '**/!(index).md', '!**/_*.md'],
      generateId: ({ entry }) => docSlug(entry),
    }),
    schema: docsSchema({
      extend: z.object({
        date: z.union([z.string(), z.date()]).optional(),
        comments: z.boolean().default(true),
        tags: z.union([z.string(), z.array(z.string())]).optional(),
        categories: z.union([z.string(), z.array(z.string())]).optional(),
      }),
    }),
  }),
};

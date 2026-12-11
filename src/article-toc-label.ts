import { defineRouteMiddleware } from '@astrojs/starlight/route-data';

const articlePath = /^docs\/[^/]+\/(?!index\.md$)[^/]+\.md$/;

export const onRequest = defineRouteMiddleware(({ locals }) => {
  const { entry, lang } = locals.starlightRoute;
  if (lang !== 'zh-CN' || !articlePath.test(entry.filePath)) return;

  // Both desktop and mobile Starlight components use this translation key.
  locals.t = new Proxy(locals.t, {
    apply(translate, thisArg, args) {
      if (args[0] === 'tableOfContents.onThisPage') args[0] = 'blog.articleTocTitle';
      return Reflect.apply(translate, thisArg, args);
    },
  });
});

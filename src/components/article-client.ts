async function zoomImages(content: Element) {
  const images = content.querySelectorAll<HTMLImageElement>('img:not(a img, summary img)');
  if (!images.length) return;
  for (const image of images) {
    const link = document.createElement('a');
    link.href = image.currentSrc || image.src;
    link.className = 'blog-lightbox';
    link.dataset.gallery = 'article-images';
    link.setAttribute('aria-label', image.alt ? `放大图片：${image.alt}` : '放大图片');
    image.before(link);
    link.append(image);
  }
  const { default: GLightbox } = await import('glightbox');
  GLightbox({ selector: '.blog-lightbox' });
}

function foldCode(content: Element) {
  for (const [index, block] of Array.from(content.querySelectorAll('.expressive-code pre')).entries()) {
    const lines = block.querySelectorAll('.ec-line');
    if (lines.length < 10) continue;
    const id = `blog-code-${index + 1}`;
    const expandLabel = `展开全部 ${lines.length} 行`;
    const button = document.createElement('button');
    block.id = id;
    block.classList.add('blog-code-folded');
    button.type = 'button';
    button.className = 'blog-code-toggle';
    button.textContent = expandLabel;
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-controls', id);
    button.addEventListener('click', () => {
      const folded = block.classList.toggle('blog-code-folded');
      button.textContent = folded ? expandLabel : '收起代码';
      button.setAttribute('aria-expanded', String(!folded));
    });
    block.closest('.expressive-code')?.after(button);
  }
}

async function renderDiagrams(content: Element) {
  const diagrams = content.querySelectorAll<HTMLElement>('.blog-mermaid');
  if (!diagrams.length) return;
  const { default: mermaid } = await import('mermaid');
  mermaid.initialize({ startOnLoad: false, theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'default' });
  await mermaid.run({ nodes: diagrams, suppressErrors: true });
}

export function enhanceArticle() {
  const content = document.querySelector('.sl-markdown-content');
  if (!content) return;
  foldCode(content);
  void zoomImages(content).catch(console.error);
  void renderDiagrams(content).catch(console.error);
}

import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/common'
import 'highlight.js/styles/atom-one-dark.css'

const md = new MarkdownIt({
  html: false, // 关闭原始 HTML，降低 XSS 风险
  linkify: true,
  breaks: true,
  highlight(str: string, lang: string): string {
    const encodedCode = encodeURIComponent(str)
    const langLabel = md.utils.escapeHtml(lang || 'text')
    let codeHtml = md.utils.escapeHtml(str)
    let cls = 'hljs'
    if (lang && hljs.getLanguage(lang)) {
      try {
        codeHtml = hljs.highlight(str, { language: lang }).value
        cls = `hljs language-${md.utils.escapeHtml(lang)}`
      } catch {
        /* fallthrough */
      }
    }
    return (
      `<div class="la-code-block">` +
      `<div class="la-code-header">` +
      `<span class="la-code-lang">${langLabel}</span>` +
      `<button type="button" class="la-code-copy" data-copy-code="${encodedCode}">复制</button>` +
      `</div>` +
      `<pre><code class="${cls}">${codeHtml}</code></pre>` +
      `</div>`
    )
  },
})

export function renderMarkdown(text?: string | null): string {
  if (!text) return ''
  return md.render(text)
}

export async function handleMarkdownCopyClick(e: MouseEvent, onSuccess?: () => void) {
  const btn = (e.target as HTMLElement | null)?.closest<HTMLButtonElement>('[data-copy-code]')
  if (!btn) return
  const raw = btn.getAttribute('data-copy-code')
  if (!raw) return
  try {
    await navigator.clipboard.writeText(decodeURIComponent(raw))
    btn.textContent = '已复制'
    onSuccess?.()
    window.setTimeout(() => {
      if (btn.isConnected) btn.textContent = '复制'
    }, 1500)
  } catch {
    /* ignore clipboard errors */
  }
}

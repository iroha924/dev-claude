import rehypeShikiFromHighlighter from '@shikijs/rehype/core'
import { CheckIcon, CopyIcon } from 'lucide-react'
import { use, useState } from 'react'
import Markdown from 'react-markdown'
import rehypeSlug from 'rehype-slug'
import remarkFrontmatter from 'remark-frontmatter'
import remarkGfm from 'remark-gfm'
import { createHighlighterCore } from 'shiki/core'
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript'
import bash from 'shiki/langs/bash.mjs'
import json from 'shiki/langs/json.mjs'
import markdown from 'shiki/langs/markdown.mjs'
import sql from 'shiki/langs/sql.mjs'
import typescript from 'shiki/langs/typescript.mjs'
import yaml from 'shiki/langs/yaml.mjs'
import vitesseDark from 'shiki/themes/vitesse-dark.mjs'
import vitesseLight from 'shiki/themes/vitesse-light.mjs'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

// 言語とテーマを名指しで読む。`@shikijs/rehype` の既定入口は全言語(200 以上)の文法を
// 抱き込むので、この 6 つだけを持つ core 構成にしている。実測で docs 配下に出てくる
// フェンスは yaml 34 / bash 12 / ts 2 / markdown 2 / text 2 だけ。
// 正規表現エンジンは JS 実装を選び、Oniguruma の wasm を落とさないようにしている。
const highlighterPromise = createHighlighterCore({
  themes: [vitesseLight, vitesseDark],
  langs: [yaml, bash, typescript, markdown, json, sql],
  engine: createJavaScriptRegexEngine(),
})

/** コードブロックを写せるようにする。長い設定をアプリから持ち出すのに要る。 */
function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <Button
      variant="ghost"
      size="icon"
      className="absolute top-2 right-2 size-7 opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
      aria-label="コードを写す"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setDone(true)
          setTimeout(() => setDone(false), 1200)
        })
      }}
    >
      {done ? <CheckIcon className="text-ok size-3.5" /> : <CopyIcon className="size-3.5" />}
    </Button>
  )
}

export type Heading = { depth: number; text: string; id: string }

/**
 * 本文中の見出しを拾う。目次を作るために使う。
 * rehype-slug と同じ規則で id を作らないとリンクがずれるので、id はここでは作らず
 * 描画側(rehype-slug)が付けたものと同じ規則を使う。
 */
export function extractHeadings(md: string): Heading[] {
  const out: Heading[] = []
  let inFence = false
  for (const line of md.split('\n')) {
    if (line.startsWith('```')) inFence = !inFence
    if (inFence) continue
    const m = line.match(/^(#{1,4})\s+(.+)$/)
    if (!m) continue
    const text = m[2].replace(/[`*_]/g, '').trim()
    // github-slugger(rehype-slug の実装)と同じ: 小文字化・記号を落とす・空白をハイフン
    const id = text
      .toLowerCase()
      .replace(/[^\p{L}\p{N}\s-]/gu, '')
      .trim()
      .replace(/\s+/g, '-')
    out.push({ depth: m[1].length, text, id })
  }
  return out
}

export function MarkdownView({ source, className }: { source: string; className?: string }) {
  // React 19 の use()。ハイライタの初期化を待つ間は上位の Suspense が受け持つ。
  const highlighter = use(highlighterPromise)

  return (
    <div
      className={cn(
        // 見出し・本文・表・引用の間隔をここで一括して決める。
        'text-[0.9375rem] leading-relaxed',
        '[&>*+*]:mt-4',
        '[&_h1]:mt-0 [&_h1]:mb-6 [&_h1]:text-2xl [&_h1]:font-semibold [&_h1]:tracking-tight',
        '[&_h2]:mt-10 [&_h2]:mb-3 [&_h2]:border-b [&_h2]:pb-2 [&_h2]:text-lg [&_h2]:font-semibold',
        '[&_h3]:mt-7 [&_h3]:mb-2 [&_h3]:text-base [&_h3]:font-semibold',
        '[&_h4]:mt-5 [&_h4]:mb-1.5 [&_h4]:text-sm [&_h4]:font-semibold',
        '[&_p]:leading-relaxed',
        '[&_strong]:font-semibold',
        '[&_a]:text-accent-strong [&_a]:underline [&_a]:underline-offset-2',
        '[&_ul]:list-disc [&_ul]:space-y-1.5 [&_ul]:pl-5',
        '[&_ol]:list-decimal [&_ol]:space-y-1.5 [&_ol]:pl-5',
        '[&_li>ul]:mt-1.5 [&_li>ol]:mt-1.5',
        '[&_code]:bg-muted [&_code]:rounded [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-[0.85em]',
        '[&_pre_code]:bg-transparent [&_pre_code]:p-0',
        '[&_blockquote]:border-l-decor [&_blockquote]:text-muted-foreground [&_blockquote]:border-l-2 [&_blockquote]:pl-4',
        '[&_table]:w-full [&_table]:text-sm',
        '[&_th]:border-b [&_th]:px-3 [&_th]:py-2 [&_th]:text-left [&_th]:font-semibold',
        '[&_td]:border-b [&_td]:px-3 [&_td]:py-2 [&_td]:align-top',
        '[&_hr]:border-border [&_hr]:my-8',
        className,
      )}
    >
      <Markdown
        remarkPlugins={[remarkGfm, remarkFrontmatter]}
        rehypePlugins={[
          rehypeSlug,
          [
            rehypeShikiFromHighlighter,
            highlighter,
            { themes: { light: 'vitesse-light', dark: 'vitesse-dark' }, fallbackLanguage: 'text' },
          ],
        ]}
        components={{
          // pre をラップして写しボタンを載せる
          pre({ children, ...props }) {
            const text = codeTextOf(children)
            return (
              <div className="group relative">
                <pre
                  {...props}
                  className="overflow-x-auto rounded-md border p-4 text-[0.8125rem] leading-relaxed"
                >
                  {children}
                </pre>
                {text && <CopyButton text={text} />}
              </div>
            )
          },
        }}
      >
        {source}
      </Markdown>
    </div>
  )
}

/** <pre> の子から生のテキストを拾う。写しボタンに渡す値。 */
function codeTextOf(node: React.ReactNode): string {
  if (typeof node === 'string') return node
  if (Array.isArray(node)) return node.map(codeTextOf).join('')
  if (node && typeof node === 'object' && 'props' in node) {
    const props = (node as { props?: { children?: React.ReactNode } }).props
    return codeTextOf(props?.children)
  }
  return ''
}

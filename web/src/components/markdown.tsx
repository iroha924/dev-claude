import rehypeShikiFromHighlighter from '@shikijs/rehype/core'
import { CheckIcon, ChevronDownIcon, CopyIcon } from 'lucide-react'
import { use, useState } from 'react'
import Markdown from 'react-markdown'
import rehypeSlug from 'rehype-slug'
import remarkCjkFriendly from 'remark-cjk-friendly'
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
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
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
      // タッチ端末に hover は無い。lg 未満では常に見せる(隠すと押せなくなる)
      className="absolute top-2 right-2 size-7 transition-opacity lg:opacity-0 lg:group-hover:opacity-100 lg:focus-visible:opacity-100"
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

// HTML コメントを本文から切り出す。
//
// rules には `<!-- 出典（…指示ではない）: … -->` のように、**Claude に指示として
// 読ませないため**に意図的にコメントへ入れた背景と出典がある。中身は人間には価値が
// あるので、消さずに本文と分けて出す。地の文に混ぜると「指示ではない」注記が
// 規範のように読めてしまうので、畳んだ別枠に置く。
const HTML_COMMENT = /<!--([\s\S]*?)-->/g

export function MarkdownView({ source, className }: { source: string; className?: string }) {
  // React 19 の use()。ハイライタの初期化を待つ間は上位の Suspense が受け持つ。
  const highlighter = use(highlighterPromise)

  const notes = [...source.matchAll(HTML_COMMENT)].map((m) => m[1].trim()).filter(Boolean)
  const body = source.replace(HTML_COMMENT, '').replace(/\n{3,}/g, '\n\n')

  return (
    <div
      className={cn(
        // 見出し・本文・表・引用の間隔をここで一括して決める。
        // min-w-0 が要る: 無いとコードブロックの長い行が親を押し広げ、
        // pre の overflow-x-auto より先にレイアウトが横へ伸びてしまう。
        'min-w-0 text-[0.9375rem] leading-relaxed',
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
        '[&_table]:w-full [&_table]:text-xs sm:[&_table]:text-sm',
        // 表と長い行の折り返し。日本語は任意位置で折れるが URL や識別子は折れない
        '[&_p]:break-words [&_li]:break-words [&_td]:break-words [&_th]:break-words',
        // 狭い画面では詰める。rules の表は 3 列あるので余白が効く
        '[&_th]:border-b [&_th]:px-2 [&_th]:py-2 [&_th]:text-left [&_th]:font-semibold sm:[&_th]:px-3',
        '[&_td]:border-b [&_td]:px-2 [&_td]:py-2 [&_td]:align-top sm:[&_td]:px-3',
        '[&_hr]:border-border [&_hr]:my-8',
        className,
      )}
    >
      <Markdown
        // remark-cjk-friendly は CommonMark の CJK 拡張。これが無いと
        // `**…。**そこに` のような強調が閉じない — 閉じる ** が句読点の直後かつ
        // 文字の直前だと right-flanking にならないため。実測でリポジトリ内に 43 箇所ある。
        remarkPlugins={[remarkGfm, remarkFrontmatter, remarkCjkFriendly]}
        rehypePlugins={[
          rehypeSlug,
          [
            rehypeShikiFromHighlighter,
            highlighter,
            { themes: { light: 'vitesse-light', dark: 'vitesse-dark' }, fallbackLanguage: 'text' },
          ],
        ]}
        components={{
          // pre をラップして写しボタンを載せる。
          // node は react-markdown が渡す構文木で DOM 属性ではない。{...props} に
          // 混ぜたままだと node="[object Object]" として出力される。
          pre({ children, node: _node, ...props }) {
            const text = codeTextOf(children)
            return (
              <div className="group relative min-w-0 max-w-full">
                <pre
                  {...props}
                  className="max-w-full overflow-x-auto rounded-md border p-3 text-[0.8125rem] leading-relaxed sm:p-4"
                >
                  {children}
                </pre>
                {text && <CopyButton text={text} />}
              </div>
            )
          },
          // 折り返しても入り切らない表(URL や長い識別子を含む列)がページ全体を
          // 押し広げないように、表だけを横へ流す面に載せる。
          table({ node: _node, ...props }) {
            return (
              <div className="max-w-full overflow-x-auto">
                <table {...props} />
              </div>
            )
          },
        }}
      >
        {body}
      </Markdown>

      {notes.length > 0 && (
        <Collapsible className="mt-10">
          <CollapsibleTrigger className="text-muted-foreground hover:text-foreground flex items-center gap-1.5 text-xs">
            <ChevronDownIcon className="size-3 transition-transform data-[state=open]:rotate-180" />
            文書内の注記 {notes.length} 件（本文には出ない背景・出典）
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-3 space-y-4">
            {notes.map((n) => (
              <div
                key={n.slice(0, 60)}
                className="border-l-decor text-muted-foreground border-l-2 pl-4 text-xs leading-relaxed whitespace-pre-wrap"
              >
                {n}
              </div>
            ))}
          </CollapsibleContent>
        </Collapsible>
      )}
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

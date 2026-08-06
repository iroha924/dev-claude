import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { type Plugin, defineConfig, loadEnv } from 'vite'

const REPO = fileURLToPath(new URL('..', import.meta.url))

/**
 * 開発時に /api/search を Vite 自身が配信する。
 *
 * 本番の Vercel Function と**同じ `api/search.ts` を呼ぶ**。ここに検索処理を書き直すと
 * ローカルで通っても本番で落ちる経路ができる(認可の分岐が特に危ない)。
 * vercel dev を使わないのは、Vite の HMR を保ったまま動かしたいから。
 *
 * 読み込みに `ssrLoadModule` を使うのが要点。素の `import()` だと Node の ESM
 * リゾルバを通り、拡張子なしの相対 import が `ERR_MODULE_NOT_FOUND` になる。
 * **拡張子を付けて回避してはいけない**: Vercel は関数をバンドルせず自前の TS で
 * トランスパイルするので、`../lib/authz.ts` は実行時に存在しない `.ts` を指したまま
 * になり Bun の `ResolveMessage` で 500 になる(2026-08-06 にビルドログとランタイム
 * ログで確認)。本番コードは拡張子なしに保ち、開発側を Vite の解決に載せる。
 */
function devApi(): Plugin {
  return {
    name: 'dev-api',
    apply: 'serve',
    configureServer(server) {
      // Vite の envDir は web/ なので、リポジトリ直下の .env は自分で読む。
      // secret key はここに入っても**サーバー側のプロセスだけ**で、バンドルには載らない。
      Object.assign(process.env, loadEnv('development', REPO, ''))

      server.middlewares.use('/api/search', (req, res) => {
        const chunks: Buffer[] = []
        req.on('data', (c: Buffer) => chunks.push(c))
        req.on('end', async () => {
          try {
            const mod = await server.ssrLoadModule(`${REPO}api/search.ts`)
            const handler = mod.default as { fetch: (request: Request) => Promise<Response> }
            const headers = new Headers()
            for (const [k, v] of Object.entries(req.headers)) {
              if (typeof v === 'string') headers.set(k, v)
            }
            const body = Buffer.concat(chunks)
            const out = await handler.fetch(
              new Request('http://localhost/api/search', {
                method: req.method ?? 'GET',
                headers,
                body: body.length ? body : undefined,
              }),
            )
            res.statusCode = out.status
            out.headers.forEach((v, k) => res.setHeader(k, v))
            res.end(await out.text())
          } catch (e) {
            // 開発中の読み込み失敗を JSON で返す。素の 500 だとブラウザ側で
            // 「応答が JSON ではない」しか出ず、原因が分からない。
            res.statusCode = 500
            res.setHeader('content-type', 'application/json')
            res.end(JSON.stringify({ error: `dev api の読み込みに失敗: ${String(e)}` }))
          }
        })
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), devApi()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    // api/ と lib/ は web/ の外にあるので、Vite に読ませる範囲へ明示的に含める
    fs: { allow: [REPO] },
  },
})

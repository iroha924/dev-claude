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
 */
function devApi(): Plugin {
  return {
    name: 'dev-api',
    apply: 'serve',
    async configureServer(server) {
      // Vite の envDir は web/ なので、リポジトリ直下の .env は自分で読む。
      // secret key はここに入っても**サーバー側のプロセスだけ**で、バンドルには載らない。
      Object.assign(process.env, loadEnv('development', REPO, ''))
      const handler = (await import('../api/search.ts')).default

      server.middlewares.use('/api/search', (req, res) => {
        const chunks: Buffer[] = []
        req.on('data', (c: Buffer) => chunks.push(c))
        req.on('end', async () => {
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
})

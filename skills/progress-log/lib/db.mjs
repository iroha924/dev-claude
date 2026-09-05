// DB と Voyage への接続。**資格情報はここでしか読まない。**
//
// 書き込みは CLI だけが行い、MCP は読み取り専用で繋ぐ。
// 推論する層と資格情報を持つ層を分けるため（rules/ai-agent-security.md）。

import fs from 'node:fs';
import path from 'node:path';
import pg from 'pg';

/** .env を読む。プロセスの環境変数が優先。 */
export function loadEnv(from = process.cwd()) {
  const out = { ...process.env };
  let dir = path.resolve(from);
  for (let i = 0; i < 6; i++) {
    const f = path.join(dir, '.env');
    if (fs.existsSync(f)) {
      for (const line of fs.readFileSync(f, 'utf8').split('\n')) {
        const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/);
        if (m && !process.env[m[1]]) out[m[1]] = m[2].replace(/^["']|["']$/g, '').trim();
      }
      break;
    }
    const up = path.dirname(dir);
    if (up === dir) break;
    dir = up;
  }
  return out;
}

export async function connect(env) {
  if (!env.SUPABASE_DB_URL) throw new Error('SUPABASE_DB_URL が無い。.env に Session pooler の接続文字列を入れる');
  const client = new pg.Client({ connectionString: env.SUPABASE_DB_URL, ssl: { rejectUnauthorized: false } });
  await client.connect();
  return client;
}

const VOYAGE = 'https://api.voyageai.com/v1/embeddings';

/**
 * 埋め込みを取る。**input_type を省略しない。**
 * Voyage の FAQ が "Do not omit input_type or set input_type=None" と名指しで禁じており、
 * query と document で前置プロンプトが変わる。
 */
export async function embed(env, texts, inputType) {
  if (!env.VOYAGE_API_KEY) throw new Error('VOYAGE_API_KEY が無い');
  if (!['query', 'document'].includes(inputType)) throw new Error(`input_type は query か document: ${inputType}`);
  if (texts.length === 0) return [];

  const out = [];
  // 3M TPM が voyage-4-large の上限。1 回に詰めすぎない。
  for (let i = 0; i < texts.length; i += 96) {
    const batch = texts.slice(i, i + 96);
    const res = await fetch(VOYAGE, {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Bearer ${env.VOYAGE_API_KEY}` },
      body: JSON.stringify({
        model: 'voyage-4-large',
        input: batch,
        input_type: inputType,
        output_dimension: 1024,   // pgvector の HNSW は 2000 次元まで。1024 なら索引が張れる
        output_dtype: 'float',
      }),
    });
    if (!res.ok) throw new Error(`Voyage が ${res.status}: ${(await res.text()).slice(0, 300)}`);
    const json = await res.json();
    for (const d of json.data.sort((a, b) => a.index - b.index)) out.push(d.embedding);
  }
  return out;
}

/** pgvector のリテラル。 */
export const vec = (a) => (a ? `[${a.join(',')}]` : null);

#!/usr/bin/env node
// ナレッジ DB を Claude と Codex の両方から読むための MCP サーバー。
//
// **なぜ Supabase の公式 MCP ではないか。**
// 公式 MCP は SQL を実行できるが、質問文を埋め込むために Voyage を呼べない。
// つまり意味検索ができない。埋め込みと再ランクを挟む必要があるので、自前で持つ。
//
// **読み取り専用。**書き込みの経路をここに置かない。
// 推論する層（このサーバー）と資格情報を持つ層（取り込みの CLI）を分けるため。

import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { z } from 'zod';
import { loadEnv, connect } from '../lib/db.mjs';
import { search, whatAboutPath, scopeFamily, labelOf } from '../lib/search.mjs';
import { identify } from '../lib/scope.mjs';

const env = loadEnv(process.env.PROGRESS_ENV_DIR || process.cwd());
let client = null;
const db = async () => (client ??= await connect(env));

/** いまの作業ディレクトリに対応する scope の束。未登録なら null（登録していなくても動く）。 */
async function currentScopeIds(cwd) {
  const c = await db();
  const me = identify(cwd || process.cwd());
  const r = await c.query('select id from scope where ident = $1', [me.ident]);
  if (r.rowCount === 0) return null;
  return scopeFamily(c, r.rows[0].id);
}

const fmt = (rows) => rows.map((x) => [
  `${labelOf(x)}${x.text}`,
  x.ex ? `  理由: ${x.ex}` : null,
  `  出自: ${x.scope_label} / ${x.record_id} / ${x.key}${x.at ? ` / ${String(x.at).slice(0, 10)}` : ''}`,
].filter(Boolean).join('\n')).join('\n\n');

const server = new McpServer({ name: 'knowledge', version: '0.1.0' });

server.tool(
  'search_knowledge',
  '過去の作業の決定・行き止まり・制約・検証を意味で検索する。「前に似た実装をしていないか」「なぜこの方式にしたのか」「ここは触らないと決めていなかったか」を聞くときに使う。',
  {
    question: z.string().describe('自然文の質問'),
    only_dont: z.boolean().optional().describe('やらない・棄却した・駄目だったものだけに絞る'),
    kinds: z.array(z.enum(['decision', 'option', 'event', 'boundary', 'verification', 'question'])).optional(),
    all_scopes: z.boolean().optional().describe('束の外も含めて全部から探す。既定は現在の束のみ'),
    cwd: z.string().optional(),
    limit: z.number().optional(),
  },
  async ({ question, only_dont, kinds, all_scopes, cwd, limit }) => {
    const c = await db();
    const scopeIds = all_scopes ? null : await currentScopeIds(cwd);
    const rows = await search(c, env, {
      question, kinds, limit: limit ?? 5,
      polarity: only_dont ? 'dont' : undefined,
      scopeIds: scopeIds ?? undefined,
    });
    // 束の外に強く一致するものがあれば**件数だけ**知らせる。
    // 中身は出さない（ノイズを持ち込まない）が、束ね忘れには気付ける。
    let outside = 0;
    if (scopeIds) {
      const all = await search(c, env, { question, kinds, limit: 20, polarity: only_dont ? 'dont' : undefined });
      outside = all.filter((x) => !scopeIds.includes(x.scope_id) && (x.relevance ?? 0) > 0.5).length;
    }
    const note = outside > 0
      ? `\n\n※ この束の外に強く一致するものが ${outside} 件あります（関連付けの設定漏れかもしれません）。all_scopes: true で見られます。`
      : '';
    return { content: [{ type: 'text', text: (rows.length ? fmt(rows) : '該当なし。') + note }] };
  });

server.tool(
  'check_path',
  'これから触るファイルについて「触らない」と決めた記録があるかを、パスの完全一致で引く。意味の推論をしないので、当たらなければ何も返さない。',
  { path: z.string(), cwd: z.string().optional() },
  async ({ path: p, cwd }) => {
    const c = await db();
    const scopeIds = await currentScopeIds(cwd);
    const rows = await whatAboutPath(c, p, scopeIds ?? undefined);
    return {
      content: [{
        type: 'text',
        text: rows.length
          ? `${p} について「触らない」と決めた記録が ${rows.length} 件あります。\n\n${fmt(rows)}`
          : `${p} について「触らない」と決めた記録はありません。`,
      }],
    };
  });

server.tool(
  'list_scopes',
  '登録されている作業場所と、その束を一覧する。',
  {},
  async () => {
    const c = await db();
    const r = await c.query(
      `select s.id, s.label, s.role,
              coalesce(string_agg(g.name, ', ' order by g.name), '(束なし)') as groups,
              (select count(*) from record where scope_id = s.id)::int as records
       from scope s
       left join group_member m on m.scope_id = s.id
       left join scope_group  g on g.id = m.group_id
       group by s.id order by s.label`);
    return {
      content: [{
        type: 'text',
        text: r.rows.map((x) => `${x.label}  [${x.groups}]  記録 ${x.records} 件${x.role ? ` / ${x.role}` : ''}`).join('\n') || '登録なし',
      }],
    };
  });

await server.connect(new StdioServerTransport());

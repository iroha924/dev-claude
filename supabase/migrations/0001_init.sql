-- hir4ta-developer knowledge base
-- git が SSOT。このスキーマは投影であり、全件を git から再生成できる。

create extension if not exists vector;
create extension if not exists pg_trgm;

-- ============================================================
-- knowledge
-- ============================================================

-- 適用状況は knowledge/README.md が「必ず 3 値のどれか」と定めている。
-- 2026-08-05 時点で「一部反映済み」が 1 件混入していたため、ここで機構的に弾く。
create type application_status as enum ('反映済み', '検討中', '見送り');

-- 出典の日付は「記事の公開日」と「取得日」で意味が違う。
-- 取得日はその時点のドキュメントを見たという記録で、記事の鮮度ではない。
create type source_date_kind as enum ('published', 'retrieved');

-- SKILL.md がトリアージを S/A/B、提案ステータスを 5 値と定めている。
-- check ではなく enum にするのは、supabase gen types が union 型に変換して
-- TypeScript 側でも値が固定されるため。
create type triage_level as enum ('S', 'A', 'B');
create type proposal_status as enum ('planned', 'pending', 'open', 'merged', 'rejected');

create table knowledge_items (
  id                bigint primary key generated always as identity,
  file_path         text        not null,   -- knowledge/claude-code-features.md
  topic             text        not null,   -- claude-code-features
  title             text        not null,
  added_on          date        not null,
  status            application_status not null,
  status_detail     text,                   -- 括弧内の理由や反映先パス
  unverified_note   text,                   -- 「未検証注記」欄
  source_raw        text        not null,   -- 出典行の原文。パースが不完全でも失わない
  source_title      text,
  source_url        text,
  source_date       date,
  source_date_kind  source_date_kind,
  body              text        not null,   -- 項目まるごと（表示用）
  synced_at         timestamptz not null default now(),
  unique (topic, title)
);

comment on column knowledge_items.source_raw is
  '出典行の原文。4 形態あり(公開日付き / 取得日付き / 日付なし / リンクなし)、複数リンクを含む行もあるため、構造化はベストエフォート。原文を残してパース漏れを後から検出する';

-- 検索単位。箇条書き 1 つ = 1 チャンク。
create table knowledge_chunks (
  id          bigint primary key generated always as identity,
  item_id     bigint  not null references knowledge_items(id) on delete cascade,
  seq         int     not null,           -- 項目内の出現順
  content     text    not null,           -- 箇条書きの本文（表示用）
  embed_input text    not null,           -- 実際に埋め込んだ文字列（文脈前置版）
  embedding   vector(1024) not null,      -- voyage-4-large, input_type=document
  unique (item_id, seq)
);

comment on column knowledge_chunks.embed_input is
  'Contextual Retrieval: [トピック / 項目タイトル] と適用状況を前置した文字列。埋め込み・trigram 索引・rerank の 3 箇所すべてでこれを使う。何を埋め込んだか再現できるよう保存する';

-- ベクトル索引は張らない。228 チャンク(約 930KB)では全件スキャンが exact かつ十分速く、
-- HNSW の近似による取りこぼしと、選択的なメタデータフィルタで recall が壊れる問題を回避できる。
-- 1 万件を超えたら hnsw (vector_ip_ops) を検討する。
create index knowledge_chunks_trgm on knowledge_chunks using gin (embed_input gin_trgm_ops);
create index knowledge_chunks_item on knowledge_chunks (item_id);  -- FK に索引は自動生成されない
create index knowledge_items_status on knowledge_items (status);
create index knowledge_items_topic on knowledge_items (topic);

-- ============================================================
-- ルーティンの帳簿
-- ============================================================

create table timeline_items (
  id       bigint primary key generated always as identity,
  run_date date not null,
  title    text not null,
  url      text,
  source   text not null,
  triage   triage_level not null,
  note     text,
  unique (run_date, title)
);

create index timeline_items_date on timeline_items (run_date desc);

create table proposals (
  id         bigint primary key generated always as identity,
  proposed_on date  not null,
  title      text   not null,
  status     proposal_status not null,
  reason     text,                        -- rejected のときだけ入る（リジェクト記憶の実体）
  branch     text,
  pr_url     text,
  attempts   int    not null default 0,
  source_url text,
  findings   text[] not null default '{}',
  unique (proposed_on, title)
);

create table scorecards (
  id            bigint primary key generated always as identity,
  scored_on     date    not null,
  method        text    not null,          -- area-avg-v3
  score         numeric not null,
  prev_score    numeric,                   -- method が変わる回は null（仕様）
  open_findings int,
  area_scores   jsonb   not null,
  highlights    text[]  not null default '{}',
  note          text,
  unique (scored_on, method)
);

create table freshness (
  path        text primary key,
  verified_on date                         -- null = 未検証
);

-- ============================================================
-- RLS: 認証済みのみ読める。書き込みは secret key (sb_secret_...) が RLS をバイパスして行う。
-- 公開したくなったら to authenticated を to anon, authenticated に変えるだけ。
-- ============================================================

alter table knowledge_items  enable row level security;
alter table knowledge_chunks enable row level security;
alter table timeline_items   enable row level security;
alter table proposals        enable row level security;
alter table scorecards       enable row level security;
alter table freshness        enable row level security;

create policy read_authenticated on knowledge_items  for select to authenticated using (true);
create policy read_authenticated on knowledge_chunks for select to authenticated using (true);
create policy read_authenticated on timeline_items   for select to authenticated using (true);
create policy read_authenticated on proposals        for select to authenticated using (true);
create policy read_authenticated on scorecards       for select to authenticated using (true);
create policy read_authenticated on freshness        for select to authenticated using (true);

-- Postgres は「GRANT で入口を開け、RLS が行を絞る」2 段構造。ポリシーだけでは読めない。
-- Supabase は public スキーマに既定 GRANT を持つが、それに依存せず明示する。
-- anon には GRANT しない: RLS が誤って無効化されても anon はテーブルに触れない(多層防御)。
grant select on
  knowledge_items, knowledge_chunks, timeline_items, proposals, scorecards, freshness
  to authenticated;
-- 関数への grant execute はこのファイル末尾（関数を作った後）にある

-- ============================================================
-- 検索: 候補生成
-- ベクトル(exact) と trigram の和集合を返す。rerank は呼び出し側(voyage)で行う。
-- ============================================================

create or replace function search_candidates(
  query_embedding vector(1024),
  query_text      text,
  vec_limit       int default 100,
  txt_limit       int default 100,
  total_limit     int default 150
)
returns table (
  chunk_id       bigint,
  item_id        bigint,
  topic          text,
  title          text,
  status         application_status,
  status_detail  text,
  source_url     text,
  added_on       date,
  content        text,
  embed_input    text,
  vec_similarity real,
  txt_similarity real
)
language sql
stable
security invoker
set search_path = public
-- word_similarity を使う。similarity() は分母が文書全体の trigram 数になるため、
-- 短いクエリでは 0.01 程度しか出ず既定閾値 0.3 で全件落ちる(2026-08-06 に pgvector/pg17 で実測:
-- クエリ「フック」で similarity=0.0087〜0.0128 に対し word_similarity=0.25、
-- 技術用語「paths」は similarity=0.0536 に対し word_similarity=1.0000)。
-- 既定 0.6 は日本語だと厳しいので下げ、最終順位は rerank に委ねる。
set pg_trgm.word_similarity_threshold = 0.2
as $$
  with vec as (
    select c.id, -(c.embedding <#> query_embedding)::real as sim
    from knowledge_chunks c
    order by c.embedding <#> query_embedding
    limit vec_limit
  ),
  txt as (
    select c.id, word_similarity(query_text, c.embed_input)::real as sim
    from knowledge_chunks c
    where query_text <% c.embed_input   -- word_similarity 版の演算子。GIN gin_trgm_ops が使える
    order by sim desc
    limit txt_limit
  ),
  merged as (
    select coalesce(v.id, t.id) as id, v.sim as vec_sim, t.sim as txt_sim
    from vec v full outer join txt t on v.id = t.id
  )
  select c.id, i.id, i.topic, i.title,
         i.status, i.status_detail, i.source_url, i.added_on,
         c.content, c.embed_input,
         m.vec_sim, m.txt_sim
  from merged m
  join knowledge_chunks c on c.id = m.id
  join knowledge_items  i on i.id = c.item_id
  -- 候補段階の並びは rerank に渡す順序でしかない。最終順位は rerank が決める。
  order by coalesce(m.vec_sim, 0) + coalesce(m.txt_sim, 0) desc
  limit total_limit;
$$;

comment on function search_candidates is
  'rerank に渡す候補を集める。voyage-4-large は正規化済みなので内積(<#>)が cosine 類似度に一致し、dot の方が速い。ベクトル側は索引なしの exact なので取りこぼしがない';

grant execute on function search_candidates(vector, text, int, int, int) to authenticated;

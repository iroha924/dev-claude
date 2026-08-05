-- knowledge/ 以外にも判断が書かれている。2026-08-06 の実測で、
-- 「--no-verify を弾くフックを追加したい」というクエリに対して knowledge だけでは
-- 最高 0.395 の無関係な項目しか返らなかった。答え(README「フックを置かない方針」の
-- 27 行 → 669 行のシェルパーサに膨れて廃止した経緯)は knowledge に入っていないため。
-- documents を足した後は同じクエリで 1 位 0.754 に該当節が来る。
--
-- rules / README / CLAUDE.md / ルーティンを見出し単位でチャンク化する。
-- knowledge とは構造が違う(出典・適用状況を持たない)ので別テーブルにする。

create table documents (
  id            bigint primary key generated always as identity,
  file_path     text not null,
  kind          text not null,          -- readme / rule / claude-md / routine / skill
  title         text not null,
  heading_level int  not null,
  anchor        text,
  body          text not null,
  synced_at     timestamptz not null default now(),
  unique (file_path, title)
);

create table document_chunks (
  id          bigint primary key generated always as identity,
  document_id bigint not null references documents(id) on delete cascade,
  seq         int    not null,
  content     text   not null,
  embed_input text   not null,
  embedding   vector(1024) not null,
  unique (document_id, seq)
);

create index document_chunks_doc on document_chunks (document_id);
create index document_chunks_trgm on document_chunks using gin (embed_input extensions.gin_trgm_ops);
create index documents_kind on documents (kind);

-- knowledge 項目がどのファイルに反映されたかを構造化する。
-- 今は status_detail の文字列に埋まっている:
--   「反映済み (`claude/rules/lsp-over-grep.md` が使い分けの規範を持ち...)」
-- 配列にすると documents と結合でき、「このルールはどの知見から来たか」を逆引きできる。
-- グラフ DB を入れずに同じ問いに答えるための最小の構造(125 レコード規模では
-- GraphRAG の利得は lookup 型クエリで 0.8 ポイントしかないという 2026 年の測定がある)。
alter table knowledge_items add column applied_to text[] not null default '{}';
create index knowledge_items_applied_to on knowledge_items using gin (applied_to);

comment on column knowledge_items.applied_to is
  'status_detail から抽出した反映先ファイルパス。documents.file_path と結合して「このルールの出所」を辿る';

alter table documents        enable row level security;
alter table document_chunks  enable row level security;
create policy read_authenticated on documents       for select to authenticated using (true);
create policy read_authenticated on document_chunks for select to authenticated using (true);

grant select on documents, document_chunks to authenticated;
grant select, insert, update, delete on documents, document_chunks to service_role;

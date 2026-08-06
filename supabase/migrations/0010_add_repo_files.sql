set search_path = public, extensions;

-- claude/ 配下のファイルを丸ごと投影する。アプリで木構造をたどって中身を読むため。
--
-- documents テーブルとは役割が違う: あちらは検索のために「節」へ切り刻んだもので、
-- 対象も md の一部(rules / CLAUDE.md / scheduled-tasks)に絞ってある。こちらは
-- skills / agents / hooks や settings.json・statusline.sh も含めた**原文そのまま**。
-- 同じ文字列が 2 か所に載るが、どちらも git からの投影なので作り直せる。
--
-- 実測(2026-08-06): 43 ファイル / 350 KB、最大は history.json の 59 KB。
-- 1 行 = 1 ファイルで持って問題ない大きさ。
create table repo_files (
  path       text primary key,
  ext        text not null,
  bytes      integer not null check (bytes >= 0),
  content    text not null,
  synced_at  timestamptz not null default now()
);

comment on table repo_files is
  'claude/ 配下の原文。git が SSOT で、これはその投影。path は リポジトリルートからの相対';

-- RLS は 0002 のイベントトリガが自動で有効化するが、明示しておく
alter table repo_files enable row level security;

create policy read_owner on repo_files
  for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

grant select on repo_files to authenticated;
-- service_role に select も渡す。upsert は `on conflict do update` として実行され、
-- 既存行を読むため insert / update だけでは permission denied になる(2026-08-06 に踏んだ)。
grant select, insert, update, delete on repo_files to service_role;

-- 木を描くとき path で並べるので、前方一致と並び替えが効くようにしておく。
-- 43 行では索引は不要(seq scan の方が速い)が、テキスト比較の照合順序を固定する意味はある。
create index repo_files_path_idx on repo_files (path text_pattern_ops);

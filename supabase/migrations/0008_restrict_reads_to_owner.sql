set search_path = public, extensions;

-- 読み取りを所有者 1 人に絞る。
--
-- ここまでのポリシーは全テーブル `to authenticated using (true)` だった。これは
-- 認証であって認可ではない: publishable key はブラウザのバンドルに載る = 公開情報なので、
-- URL を知っている人が**任意の GitHub アカウントでサインインすれば全件読める**。
-- Supabase 公式のセキュリティチェックリストも `TO authenticated` 単独を
-- BOLA / IDOR として名指ししている。このリポジトリは private で、中身は個人の
-- 作業記録なので閉じる。
--
-- 許可する利用者は「行」として持つ。uuid をポリシーに直書きすると初回サインインまで
-- migration が書けない(uuid は auth.users に行ができて初めて決まる)。行にしておけば
-- schema を先に確定でき、誰を許すかは data の変更で済む。
create table app_owner (
  user_id    uuid primary key,
  note       text,
  created_at timestamptz not null default now()
);

comment on table app_owner is
  '読み取りを許可する auth.users.id。運用上 1 行だけ。空なら誰も読めない(fail closed)';

-- app_owner 自身も閉じる。自分の行しか見えないので、所有者でない人には
-- 「誰が所有者か」も分からない(0 行が返るだけ)。
alter table app_owner enable row level security;

create policy read_self on app_owner
  for select to authenticated
  using (user_id = (select auth.uid()));

grant select on app_owner to authenticated;

-- 各テーブルのポリシーを差し替える。
--
-- auth.uid() を (select ...) で包むのは Supabase の推奨。行ごとに再評価されず
-- InitPlan として 1 クエリ 1 回で済む。exists 全体も行に依存しないので同様。
--
-- 8 テーブルを DO ループでなく素で書いているのは、どのテーブルにどの述語が付くかを
-- grep 1 回で確かめられるようにするため。認可は読んで分かる形に保つ。
drop policy read_authenticated on knowledge_items;
create policy read_owner on knowledge_items for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on knowledge_chunks;
create policy read_owner on knowledge_chunks for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on documents;
create policy read_owner on documents for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on document_chunks;
create policy read_owner on document_chunks for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on timeline_items;
create policy read_owner on timeline_items for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on proposals;
create policy read_owner on proposals for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on scorecards;
create policy read_owner on scorecards for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

drop policy read_authenticated on freshness;
create policy read_owner on freshness for select to authenticated
  using (exists (select 1 from app_owner o where o.user_id = (select auth.uid())));

-- 所有者の登録は data の操作なので migration に含めない。初回サインイン後に
--   insert into app_owner (user_id, note) values ('<auth.users.id>', 'github:iroha924');
-- を 1 回実行する。手順は README「Web アプリ」に書いてある。

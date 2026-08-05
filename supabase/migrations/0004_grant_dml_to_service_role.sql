-- 同期スクリプト(sb_secret_ キー = service_role)が書き込めるようにする。
--
-- 0001 で authenticated に select だけを grant し、anon には意図的に何も grant しなかったが、
-- service_role への grant も書き忘れていた。Data API の
-- 「Automatically expose new tables」を無効にしているため Supabase 側の既定 grant も付かない。
-- service_role は bypassrls=t だが、RLS のバイパスとテーブル権限は別の層なので
-- GRANT が無いと permission denied になる(2026-08-06 に実測)。
grant select, insert, update, delete on
  knowledge_items, knowledge_chunks, timeline_items, proposals, scorecards, freshness
  to service_role;

-- identity 列のシーケンスも service_role が使えるようにする
grant usage, select on all sequences in schema public to service_role;

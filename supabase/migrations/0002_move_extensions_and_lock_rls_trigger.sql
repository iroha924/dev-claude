-- 0001 で create extension にスキーマを指定しなかったため vector / pg_trgm が public に入り、
-- Supabase の advisor が extension_in_public を WARN で出した。extensions スキーマへ移す。
--
-- 注意: 列の型 (vector(1024)) と索引の演算子クラス (gin_trgm_ops) は OID 参照なので無傷だが、
-- SQL 内の演算子 (<#>, <%) と関数 (word_similarity) は名前解決なので search_path に依存する。
-- そのため 0003 で search_candidates の search_path を直している。
alter extension vector set schema extensions;
alter extension pg_trgm set schema extensions;

-- Supabase の「Enable automatic RLS」が作る public.rls_auto_enable() は SECURITY DEFINER で
-- owner=postgres、かつ EXECUTE が PUBLIC に付いているため
-- /rest/v1/rpc/rls_auto_enable として anon からも呼べる状態だった。
-- 実体は event trigger ensure_rls (ddl_command_end) から所有者権限で動くので、
-- PUBLIC の EXECUTE を剥がしても RLS の自動有効化は機能する。
revoke execute on function public.rls_auto_enable() from public;

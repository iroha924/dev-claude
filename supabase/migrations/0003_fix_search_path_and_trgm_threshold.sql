-- 0002 で vector / pg_trgm を extensions へ移した結果、search_path = public では
-- <#> (vector 内積) と word_similarity (pg_trgm) が名前解決できなくなった。
--
-- あわせて閾値の渡し方を変える: Supabase の postgres ロールはスーパーユーザーではないため
-- 関数の set 句で pg_trgm.word_similarity_threshold を設定できない
-- (ERROR 42501: permission denied to set parameter)。
-- ローカルの Docker (postgres スーパーユーザー) では通ったが本番では通らなかった。
-- GUC に依存せず引数で受け取る形にする。
--
-- このファイル自身の search_path も固定する。0002 で vector を extensions へ移したので、
-- 引数の型 `vector(1024)` は **DDL 実行時に** 解決される — 関数内の set search_path は
-- 実行時にしか効かない。Supabase の postgres ロールは既定の search_path に extensions を
-- 含むため通るが、素の Postgres では "type vector does not exist" で落ちる(2026-08-06 実測)。
set search_path = public, extensions;

drop function if exists search_candidates(vector, text, int, int, int);

create function search_candidates(
  query_embedding vector(1024),
  query_text      text,
  txt_threshold   real default 0.2,   -- word_similarity の下限。既定 0.6 は日本語だと厳しい
  vec_limit       int  default 100,
  txt_limit       int  default 100,
  total_limit     int  default 150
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
-- extensions を含める。拡張が public の外にあるので public だけでは演算子が見えない。
set search_path = public, extensions
as $$
  with vec as (
    select c.id, -(c.embedding <#> query_embedding)::real as sim
    from knowledge_chunks c
    order by c.embedding <#> query_embedding
    limit vec_limit
  ),
  txt as (
    -- <% 演算子ではなく word_similarity() を直接使う(GUC を設定できないため)。
    -- similarity() ではないことが重要: あれは分母が文書全体の trigram 数になるので
    -- 短いクエリでは 0.01 程度しか出ない(2026-08-06 実測: クエリ「フック」で
    -- similarity=0.0087 に対し word_similarity=0.25、「paths」は 0.0536 に対し 1.0000)。
    -- 関数呼び出しなので knowledge_chunks_trgm (gin_trgm_ops) は使われず全件スキャンになるが、
    -- 218 チャンクでは問題ない。数千件を超えたら <% + set_config に戻して索引を効かせる。
    select c.id, word_similarity(query_text, c.embed_input)::real as sim
    from knowledge_chunks c
    where word_similarity(query_text, c.embed_input) > txt_threshold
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

grant execute on function search_candidates(vector, text, real, int, int, int) to authenticated;

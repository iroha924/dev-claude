set search_path = public, extensions;

-- documents 側の候補生成。knowledge の search_candidates と同じ形を返し、
-- 呼び出し側で 2 つの候補集合をまとめて rerank に渡せるようにする。
-- 別々に rerank してから混ぜると、同じ query への関連度で比べられなくなる。
create function search_documents(
  query_embedding vector(1024),
  query_text      text,
  txt_threshold   real default 0.2,
  vec_limit       int  default 100,
  txt_limit       int  default 100,
  total_limit     int  default 150
)
returns table (
  chunk_id       bigint,
  document_id    bigint,
  file_path      text,
  kind           text,
  title          text,
  anchor         text,
  content        text,
  embed_input    text,
  vec_similarity real,
  txt_similarity real
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
  with vec as (
    select c.id, -(c.embedding <#> query_embedding)::real as sim
    from document_chunks c
    order by c.embedding <#> query_embedding
    limit vec_limit
  ),
  txt as (
    select c.id, word_similarity(query_text, c.embed_input)::real as sim
    from document_chunks c
    where word_similarity(query_text, c.embed_input) > txt_threshold
    order by sim desc
    limit txt_limit
  ),
  merged as (
    select coalesce(v.id, t.id) as id, v.sim as vec_sim, t.sim as txt_sim
    from vec v full outer join txt t on v.id = t.id
  )
  select c.id, d.id, d.file_path, d.kind, d.title, d.anchor,
         c.content, c.embed_input, m.vec_sim, m.txt_sim
  from merged m
  join document_chunks c on c.id = m.id
  join documents d on d.id = c.document_id
  order by coalesce(m.vec_sim, 0) + coalesce(m.txt_sim, 0) desc
  limit total_limit;
$$;

grant execute on function search_documents(vector, text, real, int, int, int) to authenticated;

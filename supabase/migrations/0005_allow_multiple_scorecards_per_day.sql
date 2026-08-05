-- 0001 の unique(scored_on, method) が実データに合っていなかった。
-- 2026-07-27 に area-avg-v1 が 2 枚ある(初回 79 点 → 同日に 67 件を直して 99 点)。
-- history.json は同じ日に複数回の監査を許す形で、prev_score が 79 を指しているので
-- 順序にも意味がある。日付だけでは並べられないため seq を足す。
alter table scorecards add column seq int not null default 1;
alter table scorecards drop constraint scorecards_scored_on_method_key;
alter table scorecards add constraint scorecards_scored_on_method_seq_key unique (scored_on, method, seq);

comment on column scorecards.seq is
  '同じ日に同じ method で複数回監査した場合の順番。history.json の scorecards 配列の出現順に 1 から振る。prev_score がこの順序に依存する';

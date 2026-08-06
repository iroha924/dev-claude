set search_path = public, extensions;

-- 追加日の注記を構造化して持つ。
--
-- 以前は「追加日: 2026-07-28(同日に一次ソースで再検証。公開日を確定した)」のように
-- 日付の後ろの括弧に入っていて、パーサは日付だけを取り、注記は本文テキストの一部として
-- 残っていた。項目のメタ情報を yaml ブロックへ移したことで注記が本文から分離したため、
-- 受け皿を作る。33 項目のうち 15 項目が持っている。
alter table knowledge_items add column added_note text;

comment on column knowledge_items.added_note is
  '追加日に付いていた注記。後から追記・再検証した経緯が入る';

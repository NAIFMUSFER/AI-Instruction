-- One more measurement of the reading of descriptions, agreed by the owner on
-- 1 January 2027: the limit of every request of every exam in the table goes
-- from 9 to 11.5 US dollars. About 8.8 are used; one exam of 104 short texts
-- costs about 2.3. Nothing is asked by this change: an exam starts only when
-- its texts are loaded and the owner presses his button.
create or replace function acs_private.acs_reading_exam_ceiling()
returns numeric language sql immutable set search_path = pg_catalog, pg_temp
as $$ select 1150::numeric $$;
revoke all on function acs_private.acs_reading_exam_ceiling() from public, anon, authenticated;

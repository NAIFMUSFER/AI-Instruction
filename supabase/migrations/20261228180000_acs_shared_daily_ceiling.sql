-- Restrict counted operations in each shared UTC day to the owner's ceiling.
-- Preserve a stricter local setting and all existing reservations and counters.
-- The RPC takes the lesser of this value and the API's per-call setting.
do $acs$
begin
  update acs_private.acs_rate_limit_settings
     set global_day = 100
   where id is true and global_day > 100;

  if not exists (select 1 from acs_private.acs_rate_limit_settings
                  where id is true and global_day between 1 and 100) then
    raise exception 'ACS_DAILY_LIMIT_SETTINGS_REQUIRED';
  end if;
end;
$acs$;

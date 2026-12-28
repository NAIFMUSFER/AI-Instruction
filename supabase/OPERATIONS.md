# ACS database changes and privacy checks

## Compare before release

The reviewed snapshot dated 2026-12-28 ends at hosted version `20261225220412`.
The first 50 SQL files at commit `d86154a` are mapped in `migration-history.csv`.
Its hashes are of the Git files. Forty-seven version prefixes differed from
the snapshot. Four early files share two dates. The comparison column retains
the observed SQL differences. Inspect the original source differences for
`acs_spend_reserve_once`, `acs_one_resume_per_job` and `acs_server_writes`
before any reconciliation.

Run these commands from the repository root in a disposable checkout.

```sh
python tools/acs_migration_plan.py
python tools/acs_migration_plan.py --stage /tmp/acs-comparison-migrations
python tests/remediation/test_audit_migration_history.py
PG_BINDIR=/usr/lib/postgresql/16/bin python tests/remediation/test_journey_events_postgres.py
```

The optional staging directory must be new. The script copies Git SQL into
historical sequence, verifies each original file, and lists additions since
the snapshot. It has no database connection. New filenames use a unique
14-digit UTC timestamp followed by an underscore and a unique name.
The historical map should remain unchanged until another reviewed snapshot.

Compare the staged list with **current** migration history on an isolated
copy. Compare the reconstructed schema and the proposed SQL before release.
Check the separate server-write and counter restrictions on that copy using
only test writer credentials. For this release, expect only the reviewed
new changes. Stop if a rehearsal would replay old versions, alter unrelated
objects or change the historical record. Never repair a live migration
history from a filename comparison alone.

## Role and rollback checks

The server calls `acs_journey_record` with its publishable key and a separate
write proof. The new migration removes the redundant session-role grant.
The event writer, seven finisher functions and four spend watcher functions
retain their server paths under `anon`. Their proofs remain required. Neither
API role may run the private expiry function directly.

Signed-in users keep their scoped project, membership, reference, deletion,
trial and usage functions. The server-write and spend paths retain their
additional proofs. Keep both administration reports for rollback.
`acs_admin_journey` and `acs_admin_journey_since` each require the database
admin list. Test both with an allowed and an ordinary account after migration.
The earlier web server can still write events and read its report. Rolling
back server code also stops the periodic cleanup added in this release.

The private deleted-trial-use table allows two legitimate uses by one actor
at the same time. A unique constraint on that pair would lose data. Keep
private tables inaccessible. Review production query plans and actual
workload before adding or removing indexes. The journey account and project
indexes already cover non-null identifiers.

## Retention

In production, the API requests cleanup at startup and hourly while running.
Each cycle uses at most 16 calls of up to 64 old records. Each normal write
also removes up to 64. The SQL threshold is strictly older than 180 days.
The owner page reports the last attempt in this process. A full cycle may
leave a backlog. A failed call can leave the final count unknown. Check the
writer configuration and service availability on failure. To assess a
backlog on an authorized database, read aggregate counts only.

```sql
select count(*) as overdue, min(created_at) as oldest_overdue
from acs_private.acs_journey_events
where created_at < now() - interval '180 days';
```

The local recovery cache holds at most 12 replies per process. Entries
expire after 30 minutes and are swept every minute. A successful project
deletion removes its entries in the process handling it. A second process
may retain an entry until expiry. The private project copy remains the
durable recovery path.

## Sign-in checks

A successful logout invalidates the local verification for that device token.
The short-lived guard holds at most 1,024 digests per process, up to one hour
for JWTs and five minutes for opaque tokens. A restart discards that state.
Cross-process and provider-side revocation still depend on the identity
provider. Ordinary verification defaults to five seconds, capped at 30 seconds
and by token expiry. The owner panel requests fresh verification.

Use separate test accounts to confirm password recovery, rejected weak
passwords, a successful existing login and signing out of just one device.
Confirm the owner can sign in and recover access before changing authentication
settings. The Arabic leaked-password message depends on a provider refusal.
Application deployment does not enable that provider setting. The current
browser has no enrollment and challenge flow for a second factor. Test those
flows and account recovery before requiring one on the owner panel.

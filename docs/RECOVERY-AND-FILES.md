# Project plan files and recovery

## Private scan policy

The existing type, size, image normalization, PDF and DXF checks still apply.
The extra scan covers private project plan uploads, DXF inspection, saved
originals, previews and subsequent reads through the project API. It does
not scan other providers' outputs, a direct bucket client or past downloads.

For an isolated rehearsal, mount a private clamd Unix socket in the application
and CPU workers. Set ACS_PLAN_SCAN_SOCKET to its absolute path and
ACS_PLAN_SCAN_REQUIRED to 1 in that environment. The worker sends bounded
INSTREAM chunks without filenames. The scanner must accept the 5 MiB plan limit
and return a complete verdict within four seconds per scan. Monitor signature
freshness separately. Keep the socket private and present across restarts.

With the socket unset and the requirement at 0, the existing structural checks
operate alone. When required, a missing or unavailable service blocks use.
Unknown replies are treated as unavailability. A rejection stops processing.
There is no repository of rejected files. No partial upload should appear on a
scanner failure before either object is written. Existing objects are blocked
on a failed read check and remain stored pending an authorized review.
Do not report a deployed scanner based on a configured path or a mock result.

Verify the private service with approved synthetic inputs, including a
multi-page PDF, a harmless DXF and a normalized preview. Rehearse connection
failure and a controlled rejection in a private test instance. Verify both
objects are absent and a readable message is returned. Do not make the scan
mandatory on a host with no tested socket. A rollback should restore a working
private scanner or pause uploads while the service is unavailable.

## Matched recovery rehearsal

Use an isolated, read-only, stable export from one point in time. Obtain a
database backup and the actual bytes of both private buckets. Database object
metadata alone cannot supply the bytes. Run tools/offline_recovery_inventory.sql
against the corresponding isolated database snapshot with access to its metadata.
Keep the single JSON result in inventory.json. Do not paste it in tickets or logs.
Keep the data encrypted on a private volume outside the checkout. The tool
does not create encryption, fetch any cloud data or execute the database dump.

The input folder holds database.dump, inventory.json and the two private bucket
directories acs-plan-sources and acs-design-files using their original key paths.
Use trusted private folders on a POSIX system. Stop writers first. Symlinks,
extra files, unresolved object paths, empty exports and inconsistent manifests
are rejected. Keep partial or unusual exports for review. Never delete the source
to make a check pass. Use a fresh directory for each command.

```sh
python tools/offline_recovery.py seal "$EXPORT" "$NEW_PRIVATE_COPY"
python tools/offline_recovery.py restore "$NEW_PRIVATE_COPY" "$NEW_REHEARSAL" --digest "$TRUSTED_DIGEST"
```

Record the digest printed by seal separately from the archive in a trusted
operator record. The digest detects changes after sealing. It cannot establish
that a dump is genuine, usable or contemporary with an inventory. Rehearse
the database import into a new isolated database and repeat the SQL inventory
there. Compare the resulting inventory, verify access by an owner and denial to
a second account and a guest, then read back the originals and deliverables.
Keep recovery and review sidecars private and outside the delivery list.

Record the export time, restore time, count, mismatches and access results
without object names. If a check fails, stop promotion, retain the previous
working snapshot and rerun from an independently verified export. Use the
approved retention policy for rehearsal copies. Document the last successful
recovery and the measured recovery time. Never overwrite a running project.
For migration ordering and database permissions, follow supabase/OPERATIONS.md.

## Local checks

```sh
python tests/remediation/test_source_guard.py
python tests/remediation/test_offline_recovery.py
python tests/remediation/test_admin_page.py
```

The stream peer in the unit test is simulated. The integration rehearsal
requires the private engine and an isolated storage service.

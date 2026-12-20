# ACS Cube account email

Supabase Auth sends confirmation and recovery mail. Google sign-in uses a separate flow. Supabase's default SMTP service restricts delivery to project team addresses and has a very low hourly limit. Use a verified production sender for customers.

## Configure delivery

1. Open the Supabase project matching the backend's `ACS_AUTH_SUPABASE_URL`. Check **Authentication → Providers → Email** for email sign-in and **Confirm email**. Check whether a **Send Email** hook already handles delivery before editing SMTP. Preserve the current settings and templates for rollback in a restricted location.
2. In the existing transactional mail service, verify the sender and enable production delivery. Apply its DKIM and SPF records to the right hostnames, keep a single SPF policy per hostname and check DMARC alignment. Preserve the site's records and existing mailbox MX records. **Disable click tracking, link rewriting and open tracking** for account mail.
3. In **Authentication → SMTP Settings**, enable custom SMTP with that service's host, TLS port, SMTP username and password, verified From address and sender name **ACS Cube**. Keep secrets in the provider and Supabase settings. Review **Authentication → Rate Limits**, resend cooldown and provider quotas against expected traffic.
4. In **URL Configuration**, match Site URL to the production HTTPS callback. Allow the exact callback for each active official origin in `ACS_ALLOWED_ORIGINS`, including the path and trailing slash from `ACS_AUTH_SITE_URL`. Verify its TLS certificate. Avoid wildcard redirects.
5. In **Email Templates**, paste each file into its matching template and save. Preserve the single `{{ .ConfirmationURL }}` link exactly. Deploying the repository alone leaves dashboard templates unchanged.

| Template | Subject | HTML |
| --- | --- | --- |
| Confirm sign up | تأكيد بريدك الإلكتروني في ACS Cube | [signup.html](signup.html) |
| Reset password | إعادة تعيين كلمة المرور في ACS Cube | [recovery.html](recovery.html) |

## Verify before release

Use authorized test inboxes outside the project team. Repeat the matrix in Outlook and a second mail service, on mobile and desktop. Check inbox, junk and quarantine. Record UTC time, action, recipient domain and delivery event or redacted error only. Keep addresses, credentials, message bodies and links out of logs.

| Check | Expected result |
| --- | --- |
| Register a new email, then request a resend after cooldown | Each eligible request delivers its own Arabic message. The newest link returns to the expected site and grants access only after confirmation. |
| Sign out and request recovery for a confirmed test account | The latest link shows the password form without opening projects. After saving, only the new password works. Sign out again. |
| Reopen a used link | A clear error offers another request. No session or workspace opens. |
| Test an unregistered address owned by the tester | Recovery gives a neutral response without disclosing account membership. |

`node tests/remediation/test_auth_email_browser.cjs` checks the browser flow with simulated mail. Actual delivery requires the inbox checks above.

## Resolve missing or invalid messages

- **No provider event.** Check Supabase Auth logs, SMTP configuration, sender verification and quotas. Look for `ACS_ALERT auth_email_unavailable` and `email_limit` in the backend. A neutral receipt can cover a cooldown or an ineligible address.
- **Provider accepted the request.** Inspect delivery, bounce and suppression events, then check recipient filtering and SPF, DKIM and DMARC results in the message headers. Never use customer credentials for diagnosis.
- **Expired on the first click.** Check expiry, recent resends and tracking settings. Some mail scanners, including Microsoft Safe Links, can consume a single-use link before delivery. Request one fresh message after cooldown. If repeated, evaluate an explicit user-confirmation page or OTP flow with matching application support. Keep mailbox protections enabled. Avoid link previews and automated checks against live confirmation URLs.
- **Wrong destination.** Check the exact callback allowlist, Site URL and HTTPS on the initiating origin. Do not forward, log or paste the live link into a diagnostic tool.

[Supabase custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp) · [Email templates and prefetching](https://supabase.com/docs/guides/auth/auth-email-templates)

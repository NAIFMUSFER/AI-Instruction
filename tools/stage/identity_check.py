"""Local-only recovery and TOTP check for the disposable ACS staging job.

Run --configure after Supabase CLI init, before start. Run with no arguments
while the local Supabase and ACS containers are up. Never follow email links.
"""

import base64
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
import uuid

from supabase_check import CheckFailed, SUPABASE, gateway, local_key, request, require

TEMPLATE = "<p>ACS-LOCAL-OTP={{ .Token }}</p>\n"
RECOVERY = {"subject": "ACS local recovery", "content_path": "./supabase/templates/acs-recovery.html"}
TOTP = {"enroll_enabled": True, "verify_enabled": True}


def configuration(prepare):
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_EVENT_NAME") == "push"
            and os.environ.get("GITHUB_REF") == "refs/heads/acs-staging-20261228",
            "dedicated staging runner required")
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True) / "acs-supabase"
    directory = root / "supabase"
    path = directory / "config.jsonc"
    require(path.resolve(strict=True) == path
            and not (directory / ".temp/project-ref").exists()
            and not (directory / ".env").exists() and not (root / ".env").exists()
            and not any(k.startswith(("SUPABASE_AUTH_", "GOTRUE_", "SMTP_")) for k in os.environ),
            "isolated CLI directory without auth overrides required")
    # Pinned CLI template uses whole-line comments and optional trailing commas.
    text = "\n".join(line for line in path.read_text().splitlines() if not line.lstrip().startswith("//"))
    config = json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    auth = config["auth"]
    email = auth["email"]
    require(config["project_id"] == "acs-supabase" and config["api"]["port"] == SUPABASE
            and config["local_smtp"] == {"enabled": True, "port": 54324}
            and auth["site_url"] == "http://127.0.0.1:3000" and "external_url" not in auth
            and "smtp" not in email and "hook" not in auth
            and email["enable_confirmations"] is False and email["otp_length"] == 6,
            "default local Auth and Mailpit required")
    template = directory / "templates/acs-recovery.html"
    require(template.resolve() == template, "local template path")
    if prepare:
        template.parent.mkdir(exist_ok=True)
        with template.open("x", encoding="utf-8") as stream:
            stream.write(TEMPLATE)
        auth["mfa"]["totp"] = TOTP
        email["template"] = {"recovery": RECOVERY}
        path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    require(auth["mfa"]["totp"] == TOTP and email["template"] == {"recovery": RECOVERY}
            and template.read_text() == TEMPLATE, "local TOTP and recovery template")


def inbox(message_id=None):
    path = "/api/v1/messages"
    if message_id is not None:
        require(re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", message_id), "Mailpit message ID")
        path = "/api/v1/message/" + message_id
    connection = http.client.HTTPConnection("127.0.0.1", 54324, timeout=5)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        require(response.status == 200, "local Mailpit API")
        return json.loads(response.read(1048576))
    finally:
        connection.close()


def receive_code(email):
    for _ in range(40):
        for message in inbox()["messages"]:
            if [to["Address"] for to in message["To"]] != [email]:
                continue
            require(message["Subject"] == RECOVERY["subject"], "recovery email subject")
            content = inbox(message["ID"])
            code = re.search(r"ACS-LOCAL-OTP=([0-9]{6})\b", content["HTML"])
            require(code, "recovery code")
            return code.group(1)
        time.sleep(0.5)
    raise CheckFailed("local email delivery")


def totp(secret, now):
    # RFC 6238 defaults used by the local Auth app authenticator.
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.digest(key, (int(now) // 30).to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 15
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7fffffff
    return f"{value % 1000000:06d}"


def run():
    configuration(False)
    key = local_key()
    require(isinstance(inbox()["messages"], list), "Mailpit readiness")

    def auth(route, body, token=None, method="POST"):
        _, raw = request(SUPABASE, method, "/auth/v1/" + route, route.split("/")[0],
                         key=key, token=token, body=body, expected=(200, 201))
        return json.loads(raw)

    email = f"acs-{uuid.uuid4().hex}@example.invalid"
    old = {"email": email, "password": secrets.token_urlsafe(32) + "aA3!"}
    uid = str(uuid.UUID(auth("signup", old)["user"]["id"]))
    # No redirect URL, no live provider, no external SMTP. Only the inline code is consumed.
    time.sleep(1.1)
    auth("recover", {"email": email})
    proof = auth("verify", {"type": "recovery", "email": email, "token": receive_code(email)})
    require(proof["user"]["id"] == uid, "recovery identity")
    password = secrets.token_urlsafe(32) + "bB5!"
    require(gateway("update-password", {"password": password}, proof["access_token"])["ok"] is True,
            "change password")
    _, refused = request(SUPABASE, "POST", "/auth/v1/token?grant_type=password", "old password",
                         key=key, body=old, expected=(400, 401))
    require(json.loads(refused).get("error_code") == "invalid_credentials", "old password refused")
    session = gateway("signin", {"email": email, "password": password})
    require(session["user"]["id"] == uid, "new password identity")
    print("Local recovery email, OTP, ACS password update and sign-in passed", flush=True)

    token = session["access_token"]
    factor = auth("factors", {"factor_type": "totp", "friendly_name": "ACS local"}, token)
    path = "factors/" + str(uuid.UUID(factor["id"]))
    if time.time() % 30 > 26:
        time.sleep(4)
    challenge = auth(path + "/challenge", {}, token)
    result = auth(path + "/verify", {"challenge_id": challenge["id"],
                                     "code": totp(factor["totp"]["secret"], time.time())}, token)
    elevated = result["access_token"]
    # Ask the running Auth server to authenticate the new token before inspecting its claims.
    user = auth("user", None, elevated, "GET")
    require(user["id"] == uid and any(f["id"] == factor["id"] and f["status"] == "verified"
                                      for f in user["factors"]), "verified TOTP factor")
    payload = elevated.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    require(claims["sub"] == uid and claims["aal"] == "aal2", "authenticated AAL2 session")
    require(gateway("signout", {}, elevated)["ok"] is True, "MFA sign-out")
    print("Local TOTP enrollment, challenge, verification, AAL2 and sign-out passed")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--configure"]:
            configuration(True)
        elif len(sys.argv) == 1:
            run()
        else:
            raise CheckFailed("unexpected arguments")
    except CheckFailed as failure:
        sys.exit(f"Isolated identity check failed at {failure}")
    except Exception as failure:
        sys.exit(f"Isolated identity check failed ({type(failure).__name__})")

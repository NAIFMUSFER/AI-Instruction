"""Exercise two disposable users on the isolated GitHub runner. No remote mode."""

import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import uuid

SUPABASE = 54321
GATEWAY = 18765
ORIGIN = "https://acs-qa.invalid"
BUCKET = "acs-plan-sources"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8A"
    "AQUBAScY42YAAAAASUVORK5CYII="
)


class CheckFailed(Exception):
    """Only constant phase names and numeric HTTP statuses may reach the log."""


def require(condition, phase):
    if not condition:
        raise CheckFailed(phase)


def local_key():
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    work = root / "acs-supabase"
    cli = root / "acs-cli/package/bin/supabase"
    require(work.resolve(strict=True) == work and cli.resolve(strict=True) == cli,
            "unexpected runner paths")
    require(not (work / "supabase/.temp/project-ref").exists(), "linked project")
    result = subprocess.run(
        [cli, "status", "-o", "json", "--agent", "no"],
        cwd=work, capture_output=True, check=True, timeout=25,
    )
    status = json.loads(result.stdout)
    require(status.get("API_URL") in ("http://127.0.0.1:54321", "http://localhost:54321"),
            "local Supabase required")
    key = status.get("ANON_KEY") or status.get("PUBLISHABLE_KEY")
    require(isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9._-]{30,4096}", key),
            "missing local public key")
    return key


def request(port, method, path, phase, *, body=None, key=None, token=None, expected=(200,)):
    # http.client neither reads proxy settings nor follows redirects.
    require(port in (SUPABASE, GATEWAY) and path.startswith("/"), "local endpoints only")
    headers = {"Origin": ORIGIN}
    if method == "PATCH":
        headers["Prefer"] = "return=representation"
    if key:
        headers["apikey"] = key
    if token:
        headers["Authorization"] = "Bearer " + token
    if isinstance(body, dict):
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    elif isinstance(body, bytes):
        headers["Content-Type"] = "image/png"
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=25)
    try:
        connection.request(method, path, body, headers)
        result = connection.getresponse()
        data = result.read(1024 * 1024)
        require(result.status in expected, f"{phase}, HTTP {result.status}")
        if port == GATEWAY:
            require(result.getheader("Access-Control-Allow-Origin") == ORIGIN, phase + " CORS")
        return result.status, data
    finally:
        connection.close()


def gateway(name, body, token=None):
    _, data = request(GATEWAY, "POST", "/v1/auth/" + name, name, body=body, token=token)
    return json.loads(data)


def create_actor(key, label):
    credentials = {"email": f"acs-{uuid.uuid4().hex}@example.com",
                   "password": secrets.token_urlsafe(32) + "aA4!"}
    _, data = request(SUPABASE, "POST", "/auth/v1/signup", "signup",
                      body=credentials, key=key, expected=(200, 201))
    uid = str(uuid.UUID(json.loads(data)["user"]["id"]))
    session = gateway("signin", credentials)
    require(session["user"]["id"] == uid, "sign-in identity")
    result = gateway("projects", {"action": "create", "name": label}, session["access_token"])
    require(result.get("ok") is True and len(result["projects"]) == 1, "create project")
    project = result["projects"][0]
    require(project["name"] == label and project["owner_id"] == uid, "project ownership")
    return session, str(uuid.UUID(project["id"]))


def verify_projects(key, session, own, other):
    token = session["access_token"]
    result = gateway("projects", {}, token)
    require(result.get("ok") is True and [p["id"] for p in result["projects"]] == [own],
            "gateway project isolation")
    # Query both rows directly as the same member so a client-side filter cannot mask an RLS error.
    path = f"/rest/v1/acs_projects?select=id&id=in.({own},{other})"
    _, data = request(SUPABASE, "GET", path, "project RLS", key=key, token=token)
    require(json.loads(data) == [{"id": own}], "project read isolation")
    for target, allowed in ((own, True), (other, False)):
        _, data = request(SUPABASE, "PATCH", f"/rest/v1/acs_projects?id=eq.{target}&select=id",
                          "project update RLS", key=key, token=token, body={"name": "Isolated"})
        require(json.loads(data) == ([{"id": own}] if allowed else []), "project write isolation")
    _, data = request(SUPABASE, "GET", f"/rest/v1/acs_projects?select=name&id=eq.{own}",
                      "rename result", key=key, token=token)
    require(json.loads(data) == [{"name": "Isolated"}], "owner rename")


def object_operation(key, token, path, payload=None, denied=False):
    upload = payload is not None
    route = "/storage/v1/object/" + ("" if upload else "authenticated/") + BUCKET + "/" + path
    method = "POST" if upload else "GET"
    phase = f"storage {method} " + ("denial" if denied else "success")
    http_status, data = request(
        SUPABASE, method, route, phase, key=key, token=token, body=payload,
        expected=(400, 403, 404) if denied else ((200, 201) if upload else (200,)),
    )
    if denied:
        # Storage may wrap a 403 or a hidden object (404) in an HTTP 400 response.
        code = str(json.loads(data).get("statusCode")) if http_status == 400 else str(http_status)
        require(code in (("403",) if upload else ("403", "404")), phase)
    return data


def verify_objects(key, owner, project, peer):
    path = f"{project}/{uuid.uuid4()}/original"
    object_operation(key, owner, path, PNG)
    saved = object_operation(key, owner, path)
    require(saved == PNG, "owner download")
    object_operation(key, peer, path, denied=True)
    object_operation(key, peer, f"{project}/{uuid.uuid4()}/original", PNG, denied=True)
    with tempfile.TemporaryDirectory() as folder:
        backup = Path(folder) / "synthetic.png"
        backup.write_bytes(saved)
        restored_path = f"{project}/{uuid.uuid4()}/original"
        object_operation(key, owner, restored_path, backup.read_bytes())
        restored = object_operation(key, owner, restored_path)
        require(hashlib.sha256(restored).digest() == hashlib.sha256(PNG).digest(),
                "restored file checksum")
        object_operation(key, peer, restored_path, denied=True)


def run(key):
    first, a = create_actor(key, "Stage A")
    second, b = create_actor(key, "Stage B")
    require(a != b and first["user"]["id"] != second["user"]["id"], "distinct accounts")
    print("Two local sign-ins and owned projects passed", flush=True)
    for actor, own, peer, other in ((first, a, second, b), (second, b, first, a)):
        verify_projects(key, actor, own, other)
        verify_objects(key, actor["access_token"], own, peer["access_token"])
    print("Project isolation, private uploads, downloads and restored bytes passed", flush=True)
    for session in (first, second):
        renewed = gateway("refresh", {"refresh_token": session["refresh_token"]})
        require(renewed["user"]["id"] == session["user"]["id"], "refresh identity")
        require(gateway("signout", {}, renewed["access_token"]).get("ok") is True, "sign-out")
    print("Both local refresh and sign-out flows passed")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--anon"]:
            require(not sys.stdout.isatty(), "pipe the local key to the test container")
            print(local_key())
        elif len(sys.argv) == 1:
            run(local_key())
        else:
            raise CheckFailed("unexpected arguments")
    except CheckFailed as failure:
        sys.exit(f"Isolated Supabase check failed at {failure}")
    except Exception as failure:
        sys.exit(f"Isolated Supabase check failed ({type(failure).__name__})")

#!/usr/bin/env python3
"""Push files to tatudrag0n/vortexduel via Contents API (custom.github).
Usage: push_github.py "commit message" file1 [file2 ...]
"""
import sys, json, base64, urllib.request, pathlib
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

REPO = "tatudrag0n/vortexduel"
root = pathlib.Path(__file__).parent
msg, files = sys.argv[1], sys.argv[2:]

def api(method, path, body=None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/contents/{path}",
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Accept": "application/vnd.github+json", "Content-Type": "application/json"},
    )
    add_surrogate_to_request(req, "custom.github", allowed_hosts=["api.github.com"])
    with urllib.request.urlopen(req, timeout=60) as r:
        return read_json_response(r)

for f in files:
    content = base64.b64encode((root / f).read_bytes()).decode()
    try:
        sha = api("GET", f).get("sha")
    except Exception:
        sha = None
    body = {"message": msg, "content": content}
    if sha:
        body["sha"] = sha
    res = api("PUT", f, body)
    print(f, "->", res["commit"]["sha"][:10])

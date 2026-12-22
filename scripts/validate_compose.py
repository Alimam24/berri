"""Exercise real Path 2 inference, persistence and restart recovery through Central."""

import argparse
import json
import secrets
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4


API = "http://127.0.0.1:8100/api/v1/"
ROOT = Path(__file__).resolve().parents[1]
LABELS = {"correct", "partially_correct", "incorrect"}
STROKES = [[[160, 89], [168, 108], [174, 145], [183, 205], [185, 244]]]


def call(route, *, token=None, method="GET", body=None, expected=(200,)):
    headers = {"Authorization": "Bearer " + token} if token else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(API + route, method=method, headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
    try:
        response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as error:
        if error.code not in expected:
            raise RuntimeError(f"{method} {route} returned {error.code}: {error.read().decode()}") from error
        response = error
    with response:
        assert response.status in expected, (method, route, response.status)
        data = response.read()
        return json.loads(data) if data else None


def compose(*args, capture=False):
    files = ("-f", "docker-compose.yml", "-f", "docker-compose.path-2.yml")
    return subprocess.run(["docker", "compose", *files, *args], cwd=ROOT, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def register():
    email = f"compose-{uuid4().hex}@example.com"
    return call("auth/register", method="POST", body={"email": email, "password": secrets.token_urlsafe(24)},
                expected=(201,))["access_token"]


def poll(execution, token):
    seen = [execution["status"]]
    deadline = time.monotonic() + 120
    while execution["status"] in {"accepted", "processing"} and time.monotonic() < deadline:
        execution = call("executions/" + execution["id"], token=token)
        if execution["status"] != seen[-1]:
            seen.append(execution["status"])
        if execution["status"] in {"accepted", "processing"}:
            time.sleep(0.25)
    if execution["status"] != "completed":
        raise RuntimeError(f"The drawing did not complete: {execution['status']} {execution['error']}")
    return execution, seen


def path2_disk_status(request_id):
    peek = (
        "import sqlite3,sys;"
        "db=sqlite3.connect('file:/data/path2.sqlite3?mode=ro', uri=True);"
        "row=db.execute('SELECT status FROM executions WHERE request_id=?',(sys.argv[1],)).fetchone();"
        "print(row[0] if row else 'missing')"
    )
    return compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "path-2",
                   "-c", peek, request_id, capture=True).strip()


def run(restart):
    assert call("health") == {"status": "ok", "database": "ok"}
    other = register()
    token = register()
    catalogue = call("challenges?path=path_2", token=token)
    assert [row["id"] for row in catalogue] == ["p2.PS-101", "p2.PS-104", "p2.PS-108", "p2.PS-111", "p2.PS-112"]
    child = call("children", token=token, method="POST", body={"display_name": "Synthetic Compose"},
                 expected=(201,))["id"]
    child_route = f"children/{child}"
    try:
        call(child_route, token=other, expected=(404,))
        query_route = child_route + "/paths/path_2/queries"
        initial = call(query_route, token=token, method="POST", body={"query": "current", "params": {}})["result"]
        assert initial["challenge"]["id"] == "PS-101" and initial["tries"] == 0
        session = call("sessions", token=token, method="POST",
                       body={"child_id": child, "path": "path_2", "challenge_id": "p2.PS-101"},
                       expected=(201,))["id"]
        command = f"sessions/{session}/executions"
        body = {"request_id": str(uuid4()), "input": {
            "action": "submit_drawing", "challenge_id": "PS-101", "strokes": STROKES}}
        first = call(command, token=token, method="POST", body=body, expected=(201,))
        assert first["status"] == "accepted" and first["output"] is None
        completed, transitions = poll(first, token)
        assert completed["output"]["outcome"] in LABELS and completed["output"]["tries"] == 1
        assert completed["result"] is None
        call(f"executions/{first['id']}", token=other, expected=(404,))
        replay = call(command, token=token, method="POST", body=body)
        assert replay["id"] == first["id"] and replay["output"] == completed["output"]
        report = {"first_drawing": completed["output"], "first_transitions": transitions,
                  "guardian_isolation": True, "catalogue_size": len(catalogue)}
        if restart:
            outstanding = {
                **body,
                "request_id": str(uuid4()),
                "input": {**body["input"], "strokes": [[[140, 60], [160, 120], [180, 230]]]},
            }
            job = call(command, token=token, method="POST", body=outstanding, expected=(201,))
            assert job["status"] == "accepted"
            compose("kill", "-s", "SIGKILL", "path-2")
            try:
                disk_status = path2_disk_status(outstanding["request_id"])
            finally:
                compose("up", "-d", "--no-deps", "--wait", "--wait-timeout", "240", "path-2")
            assert disk_status in {"accepted", "processing"}, f"Expected interrupted work, found {disk_status}"
            recovered, transitions = poll(job, token)
            assert recovered["output"]["tries"] == 2 and recovered["output"]["outcome"] in LABELS
            old = call(f"executions/{first['id']}", token=token)
            assert old["output"] == completed["output"]
            report["restart"] = {"durable_status_before_start": disk_status,
                                 "transitions": transitions, "recovered_drawing": recovered["output"],
                                 "prior_drawing_preserved": True}

        finish = {"request_id": str(uuid4()),
                  "input": {"action": "complete_challenge", "challenge_id": "PS-101"}}
        outcome = call(command, token=token, method="POST", body=finish, expected=(201,))
        assert outcome["status"] == "completed" and outcome["result_id"]
        assert outcome["output"]["next"]["challenge"]["id"] == "PS-104"
        assert call(command, token=token, method="POST", body=finish)["result_id"] == outcome["result_id"]
        result = call(f"results/{outcome['result_id']}", token=token)
        assert result["summary"] == outcome["result"] and "strokes" not in result["summary"]
        assert call(child_route + "/results?path=path_2", token=token)["total"] == 1
        if restart:
            compose("restart", "central")
            for _ in range(90):
                try:
                    assert call("health")["database"] == "ok"
                    break
                except (OSError, RuntimeError):
                    time.sleep(1)
            persisted = call(f"results/{outcome['result_id']}", token=token)
            assert persisted == result
            assert call(f"executions/{outcome['id']}", token=token)["output"] == outcome["output"]
            report["central_restart_persistence"] = True
        report["completion"] = {"summary": result["summary"], "count": 1, "next": "PS-104"}
    finally:
        call(child_route, token=token, method="DELETE", expected=(202, 204))
        for _ in range(60):
            status = call(child_route + "/deletion-status", token=token)
            if status["status"] == "completed":
                break
            time.sleep(1)
        else:
            raise RuntimeError("The synthetic child deletion did not complete")
        call(child_route, token=token, expected=(404,))
    report["child_deletion"] = "completed"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restart", action="store_true", help="Interrupt Path 2 and restart Central in the local stack")
    parser.add_argument("--report", type=Path, required=True)
    options = parser.parse_args()
    report = run(options.restart)
    options.report.parent.mkdir(parents=True, exist_ok=True)
    options.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

"""End-to-end check of a running stack, through the web origin like a browser.

    python scripts/smoke.py [http://localhost:3200]

Lets a pump cavitate, waits for the diagnosis, sends the best technician, repairs the pump and
waits until the readings confirm the repair. Takes two to three minutes.
"""

import json
import sys
import time
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3200"
PUMP = "P-201"


class Client:
    def __init__(self, name: str) -> None:
        self._opener = build_opener(HTTPCookieProcessor(CookieJar()))
        person = {"email": f"{name}@sahyadri.example", "password": "millwright-demo"}
        self.call("/auth/login", person)

    def call(self, path: str, body: dict | None = None, method: str | None = None):
        data = None if body is None else json.dumps(body).encode()
        headers = {"content-type": "application/json"}
        request = Request(f"{BASE}/api{path}", data, headers, method=method)
        with self._opener.open(request, timeout=20) as response:
            return json.load(response)


def wait(what: str, check, seconds: int = 150):
    for _ in range(seconds):
        if (result := check()) is not None:
            print(what)
            return result
        time.sleep(1)
    raise SystemExit(f"Gave up waiting: {what}")


noor = Client("noor")
noor.call("/demo/faults", {"asset_id": PUMP, "kind": "cavitation"})


def diagnosed():
    order_id = noor.call(f"/assets/{PUMP}")["work_order_id"]
    if order_id is None:
        return None
    order = noor.call(f"/work-orders/{order_id}")
    return order if order["title"] == "Cavitation" else None


order = wait("The pump's readings were diagnosed as cavitation", diagnosed)
path = f"/work-orders/{order['id']}"
best = noor.call(f"{path}/candidates")[0]
assert not best["missing_skills"], "The first suggestion lacks a skill"
noor.call(f"{path}/assign", {"technician_id": best["id"]})
print(f"{best['name']} is on the way")

technician = Client(best["name"].split()[0].lower())
technician.call(f"{path}/start", {})
technician.call(f"{path}/steps/0", {"done": True}, "PUT")
report = {"found": "cp40#cavitation", "report": "Cleaned the suction strainer"}
technician.call(f"{path}/finish", report)


def closed():
    status = noor.call(path)["status"]
    if status == "assigned":
        raise SystemExit("The repair was sent back")
    return True if status == "closed" else None


wait("The readings confirm the repair, work order closed", closed)

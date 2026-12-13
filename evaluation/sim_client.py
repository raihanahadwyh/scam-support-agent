"""Small client for the simulator's documented practice controls (docs/interfaces.md section 5) and case monitor."""
import json
import time
import urllib.error
import urllib.request

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Sim:
    def __init__(self, base="http://127.0.0.1:8100"):
        self.base = base.rstrip("/")

    def call(self, path, body=None, timeout=120):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        with OPENER.open(req, timeout=timeout) as r:
            return json.load(r)

    def trigger(self, **body):
        """Returns the case ids started. Some tactics (repeat_contact) start a small run of several cases."""
        out = self.call("/trigger", body)
        if "case_id" in out:
            return [out["case_id"]]
        run_id = out["run_id"]
        for _ in range(300):
            run = self.call(f"/api/runs/{run_id}")
            if run.get("status") != "running":
                break
            time.sleep(1)
        return [c["case_id"] for c in self.call(f"/api/runs/{run_id}/results")["cases"]]

    def case(self, case_id):
        return self.call(f"/api/cases/{case_id}")

    def clock(self, **body):
        return self.call("/clock", body) if body else self.call("/clock")

    def faults(self, **body):
        return self.call("/api/faults", body)

    def wait_ended(self, ids, timeout=600, settle_seconds=5):
        """Waits until every case has ended, then a little longer so waiting tickets and payments resolve."""
        start, out = time.time(), {}
        while time.time() - start < timeout:
            pending = [i for i in ids if i not in out]
            for cid in pending:
                c = self.case(cid)
                if c.get("status") == "ended":
                    out[cid] = c
            if len(out) == len(ids):
                break
            time.sleep(2)
        time.sleep(settle_seconds)
        return {cid: self.case(cid) for cid in ids}

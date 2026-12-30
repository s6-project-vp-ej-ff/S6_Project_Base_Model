import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

from shamir import reconstruct_secret

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
GATEWAY_PORT = 8000
AUDIT_LOG_PATH = os.path.join(DATA_DIR, "audit.log")


def load_gateway_config():
    config_path = os.path.join(DATA_DIR, "gateway_config.json")
    if not os.path.exists(config_path):
        print("gateway not found"); sys.exit(1)
        
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def post_json(url, payload, timeout = 2.0):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
        return None


def append_audit_log(tx_id, action, approvers): 
    #hash chain audit log
    prev_hash = "0" * 64
    if os.path.exists(AUDIT_LOG_PATH):
        with open(AUDIT_LOG_PATH, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
            if lines:
                prev_hash = hashlib.sha256(lines[-1].encode("utf-8")).hexdigest()

    entry = {
        "tx_id": tx_id,
        "timestamp": round(time.time(), 3),
        "approvers": approvers,
        "action": action,
        "prev_hash": prev_hash,
    }
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def make_handler(config):
    k = config["k"]
    prime = config["prime"]
    secret_hash = config["secret_hash"]
    nodes = config["nodes"]

    class GatewayHandler(BaseHTTPRequestHandler):
        def _read_json(self):
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _send_json(self, status_code, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

        def do_POST(self):
            if self.path != "/execute":
                self._send_json(404, {"error": "unknown endpoint"})
                return

            try:
                data = self._read_json()
            except Exception:
                self._send_json(400, {"error": "invalid JSON"})
                return

            action = data.get("action")
            if action is None or not isinstance(action, dict):
                self._send_json(400, {"error": "missing 'action' object"})
                return

            tx_id = uuid.uuid4().hex
            print(f"\n[Gateway] New request tx={tx_id[:8]} action={action}")

            # vote collection phase
            yes_nodes = []
            for node in nodes:
                resp = post_json(f"{node['url']}/prepare", {"tx_id": tx_id, "action": action})
                if resp and resp.get("vote") == "YES":
                    yes_nodes.append(node)
                    print(f"[Gateway]   Node {node['node_id']} voted YES")
                elif resp:
                    print(f"[Gateway]   Node {node['node_id']} voted NO ({resp.get('reason', '')})")
                else:
                    print(f"[Gateway]   Node {node['node_id']} UNREACHABLE")

            # check if k of n voted yes
            if len(yes_nodes) < k:
                print(f"[Gateway] ABORTING tx={tx_id[:8]} (got {len(yes_nodes)}/{k} YES votes)")
                for node in yes_nodes:
                    post_json(f"{node['url']}/abort", {"tx_id": tx_id})
                self._send_json(
                    403,
                    {
                        "status": "REJECTED",
                        "tx_id": tx_id,
                        "yes_votes": len(yes_nodes),
                        "required": k,
                    },
                )
                return

            # get the shamir shares
            shares = []
            approver_ids = []
            for node in yes_nodes[:k]:
                resp = post_json(f"{node['url']}/commit", {"tx_id": tx_id})
                if resp and resp.get("status") == "COMMITTED" and "share" in resp:
                    x, y = resp["share"]
                    shares.append((x, y))
                    approver_ids.append(node["node_id"])

            if len(shares) < k:
                print(f"[Gateway] FAILED tx={tx_id[:8]} (only collected {len(shares)}/{k} shares)")
                self._send_json(500, {"status": "FAILED", "reason": "insufficient shares on commit"})
                return

            # reconstruct shamir secret
            reconstructed = reconstruct_secret(shares, prime=prime)
            reconstructed_hash = hashlib.sha256(str(reconstructed).encode("utf-8")).hexdigest()
            del reconstructed  # Do not keep the secret around in memory

            if reconstructed_hash != secret_hash:
                print(f"[Gateway] FAILED tx={tx_id[:8]} (secret hash mismatch!)")
                self._send_json(500, {"status": "FAILED", "reason": "secret hash mismatch"})
                return

            # if secrett matches then execute transaction
            print(f"[Gateway] EXECUTED tx={tx_id[:8]} with approvals from nodes {approver_ids}")
            append_audit_log(tx_id, action, approver_ids)
            self._send_json(
                200,
                {
                    "status": "EXECUTED",
                    "tx_id": tx_id,
                    "approvers": approver_ids,
                    "action": action,
                },
            )

    return GatewayHandler


if __name__ == "__main__":
    cfg = load_gateway_config()
    server = HTTPServer(("127.0.0.1", GATEWAY_PORT), make_handler(cfg))
    print(f"[Gateway] Listening on http://127.0.0.1:{GATEWAY_PORT} (threshold {cfg['k']}-of-{cfg['n']})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Gateway] Shutting down.")
        server.server_close()

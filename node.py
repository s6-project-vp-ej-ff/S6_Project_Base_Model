import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# json loads: returns dict
# json dumps: returns string

def check_policy(action, force_deny = False):

    if force_deny:
        return False, "node configured with --deny"

    if action.get("action") == "transfer" and action.get("amount", 0) > 1000:
        return False, "transfer amt exceeded"
    return True, "ok"


class NodeState:
    def __init__(self, node_id, force_deny = False):
        config_path = os.path.join(DATA_DIR, f"node_{node_id}.json")
        if not os.path.exists(config_path):
            print("node not found"); sys.exit(1)

        with open(config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)

        self.node_id: int = cfg["node_id"]
        self.port: int = cfg["port"]
        self.share: list[int] = cfg["share"]
        self.force_deny: bool = force_deny

        # transaction log: tx_id -> status
        self.txs: dict[str, str] = {}


def make_handler(state: NodeState):

    class NodeHandler(BaseHTTPRequestHandler):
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
            try:
                data = self._read_json()
            except Exception:
                self._send_json(400, {"error": "invalid JSON"})
                return

            if self.path == "/prepare":
                self._handle_prepare(data)
            elif self.path == "/commit":
                self._handle_commit(data)
            elif self.path == "/abort":
                self._handle_abort(data)
            else:
                self._send_json(404, {"error": "unknown endpoint"})

        def _handle_prepare(self, data):
            tx_id = data.get("tx_id")
            action = data.get("action")

            if not tx_id or action is None:
                self._send_json(400, {"vote": "NO", "reason": "missing tx_id or action"})
                return

            allowed, reason = check_policy(action, state.force_deny)
            if not allowed:
                print(f"[Node {state.node_id}] PREPARE tx={tx_id[:8]} -> NO ({reason})")
                self._send_json(200, {"vote": "NO", "node_id": state.node_id, "reason": reason})
                return

            state.txs[tx_id] = "PREPARED"
            print(f"[Node {state.node_id}] PREPARE tx={tx_id[:8]} -> YES")
            self._send_json(200, {"vote": "YES", "node_id": state.node_id})

        def _handle_commit(self, data):
            tx_id = data.get("tx_id")
            if state.txs.get(tx_id) != "PREPARED":
                self._send_json(400, {"status": "ERROR", "reason": "tx not in PREPARED state"})
                return

            state.txs[tx_id] = "COMMITTED"
            print(f"[Node {state.node_id}] COMMIT  tx={tx_id[:8]} -> releasing share")
            self._send_json(
                200,
                {
                    "status": "COMMITTED",
                    "node_id": state.node_id,
                    "share": state.share,
                },
            )

        def _handle_abort(self, data: dict) -> None:
            tx_id = data.get("tx_id")
            if state.txs.get(tx_id) == "PREPARED":
                state.txs[tx_id] = "ABORTED"
            print(f"[Node {state.node_id}] ABORT   tx={tx_id[:8]}")
            self._send_json(200, {"status": "ABORTED", "node_id": state.node_id})

    return NodeHandler


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 node.py <node_id> [--deny]")
        sys.exit(1)

    nid = int(sys.argv[1])
    deny_flag = "--deny" in sys.argv[2:]
    node_state = NodeState(nid, force_deny=deny_flag)

    server = HTTPServer(("127.0.0.1", node_state.port), make_handler(node_state))
    mode = " (DENY MODE)" if deny_flag else ""
    print(f"[Node {node_state.node_id}] Listening on http://127.0.0.1:{node_state.port}{mode}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n[Node {node_state.node_id}] Shutting down.")
        server.server_close()

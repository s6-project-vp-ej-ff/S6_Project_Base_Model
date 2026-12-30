import json
import urllib.error
import urllib.request

GATEWAY_URL = "http://127.0.0.1:8000/execute"


def send_action(label, action) -> None:
    print(f"\n=== Test: {label} ===")
    print(f"Sending action: {action}")

    body = json.dumps({"action": action}).encode("utf-8")
    req = urllib.request.Request(
        GATEWAY_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            status = resp.status
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        status = err.code
        data = json.loads(err.read().decode("utf-8"))
    except urllib.error.URLError as err:
        print(f"Could not reach Gateway at {GATEWAY_URL}: {err}")
        return

    print(f"Response HTTP {status}: {json.dumps(data, indent=2)}")


if __name__ == "__main__":
    amt = int(input("Enter amount to send: "))
    send_action(
        f"transfer amount={amt}",
        {"action": "transfer", "amount": amt, "to": "user"},
    )

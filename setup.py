import hashlib
import json
import os
import secrets

from shamir import PRIME, split_secret

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

def run_setup(k,n,base_port):
    os.makedirs(DATA_DIR, exist_ok=True)

    #select a secret, hash it, split into n shares
    master_secret = secrets.randbelow(PRIME - 1) + 1
    secret_hash = hashlib.sha256(str(master_secret).encode("utf-8")).hexdigest()
    shares = split_secret(master_secret,k,n,PRIME)

    #save node config
    node_dir = []
    sz = len(shares)
    for i in range(sz):
        node_id=i+1
        x,y=shares[i]
        port=base_port+i
        node_config = {
            "node_id": node_id,
            "port": port,
            "share": [x, y],
            "prime": PRIME,
        }
        node_path = os.path.join(DATA_DIR, f"node_{node_id}.json")
        f = open(node_path, "w", encoding="utf-8")
        json.dump(node_config, f, indent=2)
        f.close()

        node_dir.append({
            "node_id": node_id,
            "url": f"http://127.0.0.1:{port}",
        })

    #save gateway config
    gateway_config = {
        "k": k,
        "n": n,
        "prime": PRIME,
        "secret_hash": secret_hash,
        "nodes": node_dir,
    }

    gateway_path = os.path.join(DATA_DIR, "gateway_config.json")
    f = open(gateway_path, "w", encoding="utf-8")
    json.dump(gateway_config, f, indent=2)
    f.close()

    print("successful, saved in data/")


if __name__ == "__main__":
    run_setup(3,5,8001)

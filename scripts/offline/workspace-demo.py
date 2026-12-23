"""Exercise the live demo tenant via the public API; no external channel messages."""
import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

EMAIL = "demo@example.com"
PASSWORD = "GuildBoxDemo!2026"
QUESTIONS = [
    "Qual é o preço do corte clássico?",
    "Vocês têm estacionamento?",
    "Vocês fazem tatuagem?",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--question", action="append")
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}/api/v1"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    token = ""

    def request(path, body=None, form=False):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        data = None
        if body is not None:
            headers["Content-Type"] = (
                "application/x-www-form-urlencoded" if form else "application/json"
            )
            data = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
        req = urllib.request.Request(base + path, data=data, headers=headers)
        with opener.open(req, timeout=240) as response:
            return json.load(response)

    token = request("/auth/login", {"username": EMAIL, "password": PASSWORD}, True)["access_token"]
    agents = request("/agents")
    agent = next(a for a in agents if a["name"] == "Sofia Demo")
    results = []
    for question in args.question or QUESTIONS:
        start = time.monotonic()
        result = request(f"/ai/agents/{agent['id']}/playground", {"message": question})
        row = {"question": question, "seconds": round(time.monotonic() - start, 2), **result}
        results.append(row)
        print(json.dumps(row, ensure_ascii=False, indent=2), flush=True)
        if result.get("persisted") or result.get("channel_message_sent"):
            raise RuntimeError("Unexpected playground side effect")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print("Demo completed. Review answers, sources, warnings and latency; not an automatic accuracy score.")


if __name__ == "__main__":
    main()

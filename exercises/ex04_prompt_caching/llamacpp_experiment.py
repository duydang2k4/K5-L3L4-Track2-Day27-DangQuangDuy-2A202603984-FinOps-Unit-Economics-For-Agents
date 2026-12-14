"""Bài 4 · câu 4 (tuỳ chọn): đo hit rate và time-to-first-token của hai layout prompt trên llama.cpp.

Cần llama-server (https://github.com/ggml-org/llama.cpp/releases) và một model GGUF.

    python ex04_prompt_caching/llamacpp_experiment.py --server <llama-server> --model <model.gguf> --device Vulkan1
"""

from __future__ import annotations

import argparse
import json
import socket
import statistics
import subprocess
import time
import urllib.request

from caching import SEGMENT_TOKENS

ORDERS = ["A1", "B2", "C3", "A1", "B2", "D4", "E5", "F6", "G7", "H8"]
STABLE = ("system", "policy", "tools")

FILLER = {
    "system": "Bạn là agent chăm sóc khách hàng. Quy tắc {i}: trả lời lịch sự, ngắn gọn và đúng chính sách. ",
    "policy": "Điều {i} chính sách đổi trả và vận chuyển: khách được đổi hàng lỗi trong bảy ngày kể từ ngày nhận. ",
    "tools": "Tool {i}: lookup_order(order_id), refund(order_id, amount), update_address(order_id, address). ",
}


def post(base: str, path: str, body: dict):
    req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=600)


def tokenize(base: str, text: str) -> list[int]:
    return json.load(post(base, "/tokenize", {"content": text}))["tokens"]


def exact_tokens(base: str, template: str, n: int) -> list[int]:
    """Lặp template rồi cắt đúng n token."""
    text = "".join(template.format(i=i) for i in range(n // 8 + 1))
    tokens = tokenize(base, text)
    assert len(tokens) >= n
    return tokens[:n]


def build_prompt(base: str, stable: dict, order_id: str, index: int, stable_first: bool) -> list[int]:
    order = exact_tokens(base, f"Mã đơn: {order_id}. " + "Thông tin đơn. " * 10, SEGMENT_TOKENS["order"])
    question = exact_tokens(base, f"Câu hỏi số {index} của khách: đơn của tôi đang ở đâu? ", SEGMENT_TOKENS["question"])
    prefix = [t for name in STABLE for t in stable[name]]
    return (prefix + order if stable_first else order + prefix) + question


def timed_completion(base: str, prompt: list[int]) -> tuple[float, dict]:
    """Trả về (TTFT tính bằng ms, timings của server). TTFT đo phía client qua streaming."""
    body = {"prompt": prompt, "n_predict": 8, "temperature": 0, "stream": True,
            "cache_prompt": True, "ignore_eos": True}
    start = time.perf_counter()
    ttft, timings = None, None
    with post(base, "/completion", body) as resp:
        for line in resp:
            if not line.startswith(b"data: "):
                continue
            if ttft is None:
                ttft = (time.perf_counter() - start) * 1000
            chunk = json.loads(line[6:])
            timings = chunk.get("timings", timings)
    if timings is None:
        # Gặp trên GTX 1650 + Vulkan: GPU "device lost" giữa chừng, server không trả timings.
        raise RuntimeError("server không trả timings (GPU lỗi?); chạy lại hoặc bỏ --device")
    return ttft, timings


def start_server(args) -> tuple[subprocess.Popen, str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cmd = [args.server, "-m", args.model, "--host", "127.0.0.1", "--port", str(port),
           "-c", "16384", "-np", "1", "-ngl", "99"]
    if args.device:
        cmd += ["--device", args.device]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(600):
        if proc.poll() is not None:
            raise RuntimeError("llama-server thoát sớm")
        try:
            urllib.request.urlopen(base + "/health", timeout=2)
            return proc, base
        except OSError:
            time.sleep(0.5)
    proc.terminate()
    raise RuntimeError("llama-server không sẵn sàng")


def run_layout(args, stable_first: bool) -> list[dict]:
    proc, base = start_server(args)
    try:
        stable = {name: exact_tokens(base, FILLER[name], SEGMENT_TOKENS[name]) for name in STABLE}
        timed_completion(base, tokenize(base, "Khởi động."))  # warm-up, không tính
        rows = []
        for i, order_id in enumerate(ORDERS):
            prompt = build_prompt(base, stable, order_id, i, stable_first)
            ttft, t = timed_completion(base, prompt)
            rows.append({"order": order_id, "prompt_tokens": len(prompt), "cached": t["cache_n"],
                         "processed": t["prompt_n"], "ttft_ms": ttft})
        return rows
    finally:
        proc.terminate()
        proc.wait(timeout=30)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--device", help="ví dụ Vulkan1, xem llama-server --list-devices")
    args = parser.parse_args()

    summary = []
    for stable_first in (True, False):
        name = "prefix ổn định trước" if stable_first else "order ID lên đầu"
        rows = run_layout(args, stable_first)
        print(f"\n## {name}")
        print(f"{'#':>2} {'order':<5} {'prompt':>6} {'cached':>6} {'processed':>9} {'TTFT (ms)':>9}")
        for i, r in enumerate(rows, 1):
            print(f"{i:>2} {r['order']:<5} {r['prompt_tokens']:>6} {r['cached']:>6} "
                  f"{r['processed']:>9} {r['ttft_ms']:>9.0f}")
        # Hit = dùng lại được gần hết phần prefix ổn định (>= 90% của 8,000 token).
        hits = sum(r["cached"] >= 0.9 * sum(SEGMENT_TOKENS[n] for n in STABLE) for r in rows)
        ttfts = [r["ttft_ms"] for r in rows]
        summary.append((name, hits, len(rows),
                        sum(r["cached"] for r in rows) / sum(r["prompt_tokens"] for r in rows),
                        statistics.mean(ttfts), statistics.median(ttfts)))

    print(f"\n{'layout':<22} {'hit':>6} {'token từ cache':>15} {'TTFT TB':>9} {'TTFT median':>12}")
    for name, hits, n, share, mean, median in summary:
        print(f"{name:<22} {hits:>3}/{n:<2} {share:>15.1%} {mean:>7.0f}ms {median:>10.0f}ms")


if __name__ == "__main__":
    main()

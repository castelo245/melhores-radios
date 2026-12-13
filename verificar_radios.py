"""Testa streams de radio: online = HTTP 200/206 com audio ou playlist.
Uso: python verificar_radios.py candidatas.csv resultado.csv [limite]
"""
import csv
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "*/*",
}


def probe(row):
    url = row["stream_url"].strip()
    last = ""
    for _ in range(2):
        try:
            with requests.get(url, headers=UA, timeout=8, stream=True) as resp:
                ct = (resp.headers.get("content-type") or "").lower()
                if resp.status_code not in (200, 206):
                    last = f"http {resp.status_code}"
                    if resp.status_code in (401, 403, 404, 410):
                        break
                    continue
                chunk = b""
                for part in resp.iter_content(4096):
                    chunk += part
                    if len(chunk) >= 8192:
                        break
                text = chunk[:4096].decode("utf-8", "ignore").lower()
                playlist = "[playlist]" in text or "#extm3u" in text or "file1=" in text
                audio = (
                    any(k in ct for k in ("audio", "mpeg", "ogg", "aac", "octet-stream", "x-mpegurl", "vnd.apple"))
                    or chunk[:3] == b"ID3"
                    or chunk[:4] == b"OggS"
                    or (len(chunk) > 1 and chunk[0] == 0xFF and (chunk[1] & 0xE0) == 0xE0)
                )
                if audio or playlist:
                    return {**row, "online": "sim", "probe_info": f"http {resp.status_code}", "content_type": ct}
                last = f"http {resp.status_code} nao-audio ct={ct}"
                if "text/html" in ct:
                    break
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {str(e)[:100]}"
    return {**row, "online": "nao", "probe_info": last, "content_type": ""}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    limite = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    rows = list(csv.DictReader(open(src, encoding="utf-8")))
    if limite:
        rows = rows[:limite]
    results, done = [], 0
    with ThreadPoolExecutor(max_workers=40) as ex:
        for fut in as_completed([ex.submit(probe, r) for r in rows]):
            results.append(fut.result())
            done += 1
            if done % 1000 == 0:
                print(done, "online", sum(r["online"] == "sim" for r in results), flush=True)
    fields = list(rows[0].keys()) + ["online", "probe_info", "content_type"]
    with open(dst, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(results)
    print("DONE", len(results), "online", sum(r["online"] == "sim" for r in results))


if __name__ == "__main__":
    main()

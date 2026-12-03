#!/usr/bin/env python3
"""Publica en Discord (por webhook) los videos nuevos de una lista de canales de YouTube.
Usa los feeds RSS de YouTube: sin API key y sin cuota. Solo librería estándar."""
import json, os, re, sys, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip().strip("\"'").strip()
MAX_AGE_DAYS = int(os.environ.get("MAX_AGE_DAYS", "3"))   # ignora videos más viejos
MAX_POSTS = int(os.environ.get("MAX_POSTS", "5"))         # tope por ejecución
LIVE_RE = re.compile(r"\blive\b|\ben vivo\b|\bdirecto\b|\bstream(ing)?\b|🔴", re.I)  # directos
NS = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015"}

def read_lines(path):
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].strip()
        if line:
            out.append(line)
    return out

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def main():
    if not WEBHOOK:
        sys.exit("Falta DISCORD_WEBHOOK_URL")
    if not WEBHOOK.startswith("https://discord.com/api/webhooks/") and not WEBHOOK.startswith("https://discordapp.com/api/webhooks/"):
        sys.exit("DISCORD_WEBHOOK_URL no parece una URL de webhook de Discord (debe empezar con https://discord.com/api/webhooks/). Vuelve a copiarla y guardarla en el secret.")
    # Formato por línea: ID [sin-filtro] [sin-shorts]
    #   sin-filtro: publica todo el canal (ignora keywords.txt)
    #   sin-shorts: descarta los Shorts de ese canal
    channels = [l.split() for l in read_lines("channels.txt")]
    keywords = [k.lower() for k in read_lines("keywords.txt")]
    posted = set(json.load(open("posted.json"))) if os.path.exists("posted.json") else set()
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)

    new = []
    for ch, *flags in channels:
        try:
            root = ET.fromstring(fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={ch}"))
        except Exception as e:
            print(f"Canal {ch}: error {e}", file=sys.stderr)
            continue
        for e in root.findall("a:entry", NS):
            vid = e.findtext("y:videoId", namespaces=NS)
            title = e.findtext("a:title", namespaces=NS) or ""
            pub = datetime.fromisoformat(e.findtext("a:published", namespaces=NS).replace("Z", "+00:00"))
            if vid in posted or pub < cutoff:
                continue
            link = (e.find("a:link", NS).get("href") or "")
            if LIVE_RE.search(title):
                continue  # descarta directos
            if "sin-shorts" in flags and "/shorts/" in link:
                continue
            if keywords and "sin-filtro" not in flags and not any(k in title.lower() for k in keywords):
                continue
            new.append((pub, vid, title))

    new.sort()  # más antiguos primero
    for pub, vid, title in new[:MAX_POSTS]:
        body = json.dumps({"content": f"🎥 **{title}**\nhttps://www.youtube.com/watch?v={vid}"}).encode()
        req = urllib.request.Request(WEBHOOK, data=body, headers={"Content-Type": "application/json", "User-Agent": "wow-videos-bot"})
        urllib.request.urlopen(req, timeout=30).read()
        posted.add(vid)
        print("Publicado:", title)
    # marca también los no publicados por el tope, para no acumular deuda
    for _, vid, _ in new[MAX_POSTS:]:
        posted.add(vid)
    json.dump(sorted(posted)[-2000:], open("posted.json", "w"))

if __name__ == "__main__":
    main()

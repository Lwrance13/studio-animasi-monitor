"""Studio Animasi monitor (runs on GitHub Actions every 10 minutes, outside the Devbox).
Reads the campus worker heartbeat from Supabase (public anon key, read-only row) and fails the run when the Devbox,
the voice engine, the web app or the campus AI server is down. A failed run makes GitHub e-mail the repo owner.
Stateless reminders: first alert 8-18 minutes after the outage starts, then every 6 hours while it lasts."""
import datetime as dt
import json
import os
import sys
import urllib.request

URL, KEY = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_ANON_KEY"]
TEST = os.environ.get("TEST") == "true"
now = dt.datetime.now(dt.timezone.utc)


def minutes(ts: str) -> float:
    return (now - dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds() / 60


def alert_now(m: float) -> bool:
    return 8 <= m < 18 or (m >= 360 and m % 360 < 10)


HOW = {
    "devbox": "Devbox mati / tertidur, jadi web Studio Animasi, MYA Voice, dan AI di Devbox ikut mati. Nyalakan: buka Devbox "
              "(ComputeHub / VS Code Remote) lalu buka terminal; autostart akan menyalakan semuanya. Atau jalankan: "
              "bash ~/projects/voiceweb/start.sh && bash ~/projects/animweb/start.sh",
    "tts": "Mesin suara AI di Devbox (VoiceStudio/OmniVoice, port 3900) mati, video tidak bisa dibuatkan suara. "
           "Jalankan di terminal Devbox: bash ~/projects/voiceweb/start.sh",
    "web": "Web Studio Animasi di Devbox (port 8091) mati. Jalankan di terminal Devbox: bash ~/projects/animweb/start.sh",
    "ollama": "Server AI lokal kampus (Ollama 10.33.33.11) mati. Studio otomatis memakai Claude (Copilot) sebagai cadangan, "
              "jadi web tetap jalan. Bila berlangsung lama, hubungi admin Local-AI kampus.",
}
NAMES = {"devbox": "Devbox", "tts": "Mesin suara AI (Devbox)", "web": "Web Studio Animasi", "ollama": "Server AI lokal kampus"}

req = urllib.request.Request(f"{URL}/rest/v1/worker_status?select=id,last_seen,info&id=eq.kampus",
                             headers={"apikey": KEY, "Authorization": f"Bearer {KEY}"})
rows = json.load(urllib.request.urlopen(req, timeout=30))
down = []
if not rows:
    down.append(("devbox", 99999.0))
else:
    m = minutes(rows[0]["last_seen"])
    if m > 3:
        down.append(("devbox", m))
    else:
        for k, h in ((rows[0].get("info") or {}).get("health") or {}).items():
            if not h.get("ok") and h.get("since"):
                down.append((k, minutes(h["since"])))
if TEST and not down:
    down.append(("devbox", 10.0))

lines = []
for k, m in down:
    state = f"sejak {m:.0f} menit lalu" if m < 99999 else "belum pernah melapor"
    lines.append(f"{NAMES.get(k, k)} mati ({state}). {HOW.get(k, '')}")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a") as f:
        f.write("# Studio Animasi\n\n" + ("\n".join(f"- ⚠️ {x}" for x in lines) if lines else "- ✅ Devbox, mesin suara, web, dan AI kampus menyala.") + "\n")
due = [(k, m) for k, m in down if TEST or alert_now(m)]
for x in lines:
    print(x)
if due:
    for k, m in due:
        print(f"::error title={'[UJI] ' if TEST else ''}{NAMES.get(k, k)} mati::{HOW.get(k, '')}")
    sys.exit(1)
print("Tidak ada yang perlu dikabarkan sekarang." if down else "Semua menyala.")

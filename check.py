"""MYA Motion monitor (runs on GitHub Actions every 10 minutes, outside the Devbox).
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
    "devbox": "Devbox mati / tertidur, jadi web MYA Motion, MYA Voice, dan AI di Devbox ikut mati. Nyalakan: buka Devbox "
              "(ComputeHub / VS Code Remote) lalu buka terminal; autostart akan menyalakan semuanya. Atau jalankan: "
              "bash ~/projects/voiceweb/start.sh && bash ~/projects/animweb/start.sh",
    "tts": "Mesin suara AI di Devbox (VoiceStudio/OmniVoice, port 3900) mati, video tidak bisa dibuatkan suara. "
           "Jalankan di terminal Devbox: bash ~/projects/voiceweb/start.sh",
    "web": "Web MYA Motion di Devbox (port 8091) mati. Jalankan di terminal Devbox: bash ~/projects/animweb/start.sh",
    "ollama": "Server AI lokal kampus (Ollama 10.33.33.11) mati. Studio otomatis memakai Copilot (model paling hemat) sebagai "
              "cadangan, jadi web tetap jalan. Bila berlangsung lama, hubungi admin Local-AI kampus.",
}
NAMES = {"devbox": "Devbox", "tts": "Mesin suara AI (Devbox)", "web": "Web MYA Motion", "ollama": "Server AI lokal kampus"}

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


def wake_backup() -> str:
    """Devbox off: the backup server (private Hugging Face Space) is woken and kept awake (a free Space sleeps after
    48 hours without visits). It takes over by itself once it runs; this only makes sure it is running."""
    sid, tok = os.environ.get("HF_SPACE"), os.environ.get("HF_TOKEN")
    if not (sid and tok):
        return "server cadangan belum disiapkan"
    h = {"Authorization": f"Bearer {tok}"}
    try:
        rt = json.load(urllib.request.urlopen(urllib.request.Request(f"https://huggingface.co/api/spaces/{sid}/runtime", headers=h), timeout=30))
        stage = rt.get("stage", "?")
        if stage in ("SLEEPING", "STOPPED", "PAUSED", "RUNTIME_ERROR"):
            urllib.request.urlopen(urllib.request.Request(f"https://huggingface.co/api/spaces/{sid}/restart", headers=h, method="POST"), timeout=30)
            return f"server cadangan dibangunkan (tadinya {stage})"
        host = "https://" + sid.replace("/", "-").replace("_", "-").lower() + ".hf.space/"
        urllib.request.urlopen(urllib.request.Request(host, headers=h), timeout=30)
        return f"server cadangan {stage}"
    except Exception as e:  # noqa: BLE001 - reported in the summary, the e-mail still goes out
        return f"server cadangan tidak bisa dihubungi ({e.__class__.__name__})"


backup_note = ""
if any(k == "devbox" for k, _ in down) and not TEST:
    backup_note = wake_backup()
    bq = urllib.request.Request(f"{URL}/rest/v1/worker_status?select=last_seen,info&id=eq.cadangan",
                                headers={"apikey": KEY, "Authorization": f"Bearer {KEY}"})
    b = json.load(urllib.request.urlopen(bq, timeout=30))
    if b and minutes(b[0]["last_seen"]) < 2 and (b[0].get("info") or {}).get("state") in ("active", "draining"):
        backup_note += "; web sedang dilayani server cadangan (semua fitur jalan, lebih lambat)"
    print(backup_note)

lines = []
for k, m in down:
    state = f"sejak {m:.0f} menit lalu" if m < 99999 else "belum pernah melapor"
    lines.append(f"{NAMES.get(k, k)} mati ({state}). {HOW.get(k, '')}")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a") as f:
        f.write("# MYA Motion\n\n" + ("\n".join(f"- ⚠️ {x}" for x in lines) if lines else "- ✅ Devbox, mesin suara, web, dan AI kampus menyala.")
                + (f"\n- ⚡ {backup_note}" if backup_note else "") + "\n")
due = [(k, m) for k, m in down if TEST or alert_now(m)]
for x in lines:
    print(x)
if due:
    for k, m in due:
        extra = f" Status: {backup_note}." if k == "devbox" and backup_note else ""
        print(f"::error title={'[UJI] ' if TEST else ''}{NAMES.get(k, k)} mati::{HOW.get(k, '')}{extra}")
    sys.exit(1)
print("Tidak ada yang perlu dikabarkan sekarang." if down else "Semua menyala.")

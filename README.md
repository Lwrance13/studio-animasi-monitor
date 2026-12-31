# Studio Animasi monitor

Setiap 10 menit GitHub Actions membaca status Devbox (tabel `worker_status` di Supabase, dikirim `cloud/worker.py`
dari repo `animweb`). Bila Devbox, mesin suara, web, atau server AI kampus mati, run ini gagal dan GitHub mengirim email
"Run failed" ke pemilik repo: pertama 8–18 menit setelah mati, lalu pengingat tiap 6 jam selama masih mati.

Uji email: Actions → "Studio Animasi: cek Devbox & server AI" → Run workflow → centang "Kirim email uji".
Email dikirim ke alamat email akun GitHub (Settings → Notifications → Actions: "Only notify for failed workflows" + Email).

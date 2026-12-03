# Ringkasan berita harian

GitHub Actions menjalankan `ringkas.py` tiap sore: judul dan artikel dari RSS media → poin ringkas dengan kata-kata sendiri (Gemini) → `digest.json`.
Setiap ringkasan mencantumkan media dan tautan artikel aslinya. Untuk edukasi, bukan ajakan membeli/menjual.

Kunci API disimpan sebagai secret `GEMINI_API_KEY`, tidak pernah di dalam kode.

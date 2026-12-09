# Konteks ChatGPT — TidurKu

Salin seluruh isi dokumen ini ke percakapan ChatGPT baru saat meminta bantuan untuk project ini. Dokumen ini ditulis dari kondisi repository yang tersedia; periksa kode terbaru sebelum membuat perubahan karena implementasi dapat berubah.

## Ringkasan project

TidurKu adalah project tugas kuliah untuk pencatatan dan analisis pola tidur (II3160 TST x II3140 PWAM). Project terdiri dari backend API dan aplikasi mobile. Tujuan utamanya mencatat sesi tidur, mengelola target dan pengingat, lalu menyajikan skor, ringkasan, pola, rekomendasi, dan analisis faktor lingkungan. Data bersifat data uji; hasilnya bukan saran atau diagnosis medis.

## Stack dan topologi

- Backend: Python 3.12, FastAPI, SQLAlchemy 2, Pydantic v2, SQLite, PyJWT, bcrypt, httpx.
- Mobile: React Native dengan Expo, React Navigation, JavaScript.
- Deployment lokal: Docker Compose; `core-service` di belakang Nginx (`gateway`) yang mengekspos API melalui port 8080.
- Database default: SQLite pada `/data/tidurku.db`, dipersistenkan lewat folder `data/`.
- Backend harus ringan untuk container ARM64 dengan batas memori 256 MB.
- Zona waktu kalender/jam tidur default: `Asia/Jakarta`.

## Struktur repository

- `core-service/app/identity/`: registrasi, login, profil, autentikasi.
- `core-service/app/tracking/`: CRUD sesi tidur.
- `core-service/app/goals/`: target tidur dan rekomendasi.
- `core-service/app/analysis/`: skor, ringkasan, dan pola tidur.
- `core-service/app/reminders/`: preferensi pengingat.
- `core-service/app/environment/`: analisis faktor lingkungan.
- `core-service/app/public/`: statistik agregat anonim yang dilindungi API key.
- `core-service/app/main.py`: komposisi aplikasi dan health endpoint.
- `core-service/tests/`: pengujian backend berbasis pytest.
- `gateway/nginx.conf`: konfigurasi reverse proxy.
- `mobile/src/screens/`: layar Welcome, Login, Home, Tracker, Track, History, Detail, Insight, Goal, Profil, dan EditProfile.
- `mobile/src/context/SleepContext.js`: state akun, autentikasi, sesi, target, dan profil.
- `mobile/src/services/api.js`: HTTP client dan pemetaan sesi API ke format UI.
- `mobile/src/navigation/`: navigasi aplikasi.
- `README.md`: petunjuk menjalankan project.
- `.github/copilot-instruction.md`: instruksi repository yang lebih lengkap; baca sebelum mengubah kode backend.

## Fitur dan API yang terpasang

Router backend mencakup:

- Identity: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/me`, `PATCH /api/me`.
- Tracking: `POST /api/sleep-sessions`, `GET /api/sleep-sessions`, `GET /api/sleep-sessions/{id}`, `PUT /api/sleep-sessions/{id}`, `DELETE /api/sleep-sessions/{id}`.
- Goals: `GET /api/goal`, `PUT /api/goal`; rekomendasi tersedia lewat router rekomendasi.
- Reminders: `GET /api/reminders`, `PUT /api/reminders`.
- Analysis: endpoint ringkasan, skor, dan pola tidur.
- Environment: analisis faktor lingkungan.
- Public: endpoint agregat anonim dengan autentikasi API key.
- System: `GET /api/health`.

Dokumentasi OpenAPI tersedia pada `/api/docs` dan `/api/openapi.json`. Untuk detail path, parameter, dan skema terkini, periksa router dan OpenAPI, jangan hanya mengandalkan daftar ringkas di atas.

## Aturan domain penting

- Durasi tidur ideal orang dewasa: 7–9 jam.
- Deviasi jam tidur lebih dari 90 menit dari rata-rata dianggap tidak konsisten.
- Tiga hari berturut-turut dengan tidur kurang dari 6 jam memicu peringatan utang tidur.
- Utang tidur dihitung dari akumulasi kekurangan terhadap target selama 7 hari terakhir.
- Sesi tidur seorang pengguna tidak boleh tumpang tindih.
- Kualitas tidur bernilai 1–5.
- Rekomendasi penyesuaian dilakukan bertahap, maksimal 30 menit per langkah.
- Statistik agregat hanya boleh disajikan bila mencakup minimal 5 pengguna.
- Skor sesi 0–100 dihitung ulang dari sumber data dan tidak disimpan.

## Konvensi dan keamanan backend

- Semua endpoint menggunakan prefix `/api`.
- JSON menggunakan camelCase; kolom database menggunakan snake_case.
- ID berupa UUID4 string.
- Waktu input harus ISO 8601 dengan offset, disimpan dalam UTC, dan dikembalikan dalam UTC berakhiran `Z`.
- Perhitungan tanggal kalender dan jam tidur memakai zona waktu konfigurasi (`Asia/Jakarta` secara default).
- Format error API: `{"code":"UPPER_SNAKE","detail":"pesan bahasa Indonesia"}`. Status yang umum: 401 autentikasi, 404 sumber daya tidak ada/akses tidak tersedia, 409 konflik, 422 validasi.
- Setiap query data pribadi wajib dibatasi dengan `user_id`; jangan membocorkan data pengguna lain melalui isi error.
- `JWT_SECRET` wajib diisi dari environment dan minimal 32 karakter. Jangan pernah membaca, menyalin, atau mengungkap nilai rahasia dari `.env`.
- Password menggunakan bcrypt. Perbandingan secret/API key menggunakan `secrets.compare_digest`.
- Jangan mencatat password, token, atau API key di log.
- Antar bounded context berkomunikasi melalui fungsi service/repository publik atau `events.py`; hindari impor model konteks lain, selain kebutuhan foreign key ke users.
- Jangan menambahkan dependency berat seperti pandas, numpy, Redis, atau ORM lain tanpa alasan kuat dan persetujuan pemilik project.

## Menjalankan secara lokal

Backend dan gateway:

```sh
cp .env.example .env
# Isi JWT_SECRET dengan secret acak minimal 32 karakter.
docker compose up -d --build
```

Health check: `http://localhost:8080/api/health`  
Dokumentasi API: `http://localhost:8080/api/docs`

Mobile:

```sh
cd mobile
npm install
npx expo start
```

Android Emulator menggunakan `http://10.0.2.2:8080`; iOS Simulator menggunakan `http://localhost:8080`. Untuk perangkat fisik, set `EXPO_PUBLIC_API_URL` dalam `mobile/.env` ke alamat IP lokal komputer yang menjalankan Docker, lalu restart Expo. Jangan memasukkan file `.env` atau kredensial di prompt ChatGPT.

Aplikasi menggunakan autentikasi database backend. Buat akun lewat fitur Daftar, lalu masuk dengan akun tersebut; akun demo lama di UI tidak lagi digunakan.

## Petunjuk untuk ChatGPT yang menerima konteks ini

1. Perlakukan repository sebagai sumber kebenaran. Periksa file aktual dan instruksi `AGENTS.md`/instruksi repo yang berlaku sebelum menyunting; jangan mengasumsikan README atau konteks ini selalu terbaru.
2. Sebelum mengubah kode, rangkum singkat pemahaman dan rencana. Kerjakan hanya ruang lingkup yang diminta; hindari refactor atau dependency tambahan yang tidak diperlukan.
3. Untuk perubahan backend, pisahkan logika domain murni dari lapisan FastAPI, pertahankan aturan privasi dan timezone, dan ikuti pola paket yang sudah ada.
4. Untuk perubahan UI, pertahankan integrasi API dan desain/pola komponen yang telah ada. Jangan mengganti alur autentikasi database dengan data dummy.
5. Saat membuat atau mengubah fitur, pertimbangkan validasi, jalur error, batas nilai, dan isolasi data per pengguna. Ikuti pola pengujian project.
6. Jangan mengklaim sesuatu sudah diuji jika belum dijalankan. Laporkan file yang berubah, asumsi penting, hasil verifikasi, dan batasan yang tersisa.
7. Jangan menampilkan isi `.env`, token, password, atau secret. Bila butuh konfigurasi, gunakan nama variabel dan file contoh.

## Permintaan saya

[Tuliskan pekerjaan atau pertanyaan spesifik di sini. Sertakan perilaku yang diharapkan, layar/endpoint terkait, dan batasan yang perlu dipertahankan.]

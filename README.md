# tidurku (TidurKu)

Layanan mikro pola tidur (II3160 TST x II3140 PWAM).

## Menjalankan
    cp .env.example .env      # lalu isi JWT_SECRET
    docker compose up -d --build
    curl http://localhost:8080/api/health

Dokumentasi interaktif: `/api/docs`.

### Pengiriman email verifikasi

Backend mengirim tautan verifikasi melalui SMTP jika `SMTP_HOST` diisi. Atur
`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, dan
`EMAIL_FROM` di `.env`, lalu mulai ulang layanan dengan
`docker compose up -d --build core-service`. Untuk Gmail/Google Workspace,
gunakan `smtp.gmail.com`, port `587`, STARTTLS (`SMTP_USE_TLS=true`), dan
app password Google (bukan kata sandi login biasa). `EMAIL_FROM` harus memakai
alamat yang diizinkan penyedia SMTP. Jangan masukkan kredensial ke repositori.

Endpoint permintaan verifikasi membalas `202` secara seragam, termasuk bila
penyedia email gagal mengirim. Periksa log `core-service` untuk memastikan
pengiriman berhasil. Di produksi token tidak ditulis ke log.

## Menjalankan aplikasi mobile

Jalankan backend dengan Docker seperti langkah di atas, lalu jalankan UI:

    cd mobile
    npm install
    npx expo start

UI menggunakan API backend. Android Emulator memakai `http://10.0.2.2:8080` secara default; iOS Simulator memakai `http://localhost:8080`. Untuk ponsel fisik, salin `mobile/.env.example` menjadi `mobile/.env`, lalu ubah `EXPO_PUBLIC_API_URL` ke alamat IP lokal komputer yang menjalankan Docker, misalnya `http://192.168.1.10:8080`. Ponsel dan komputer harus berada di jaringan yang sama. Setelah mengubah alamat, mulai ulang Expo.

Akun demo lama di UI tidak lagi digunakan karena autentikasi sekarang memeriksa database backend. Buat akun lewat **Daftar**, lalu gunakan akun tersebut untuk masuk.

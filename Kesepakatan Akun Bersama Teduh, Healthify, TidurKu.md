# Kesepakatan Akun Bersama: Teduh, Healthify, TidurKu

Dec 9, 2026 · @Mel

## Tujuan dan ruang lingkup

Pengguna cukup login satu kali di aplikasi mana pun, lalu otomatis masuk ke dua aplikasi lainnya, tanpa mengetik email dan kata sandi lagi. Dokumen ini adalah aturan yang wajib ditaati ketiga kelompok agar itu terjadi dengan aman.

**Termasuk:**

- Ketiga aplikasi (Teduh, Healthify, TidurKu) bisa menerbitkan dan menerima "surat jaminan identitas" berupa token bertanda tangan.
- Pengguna bisa memulai dari aplikasi mana saja, termasuk membuat akun baru.
- Aturan menyambungkan akun yang sudah ada, penghapusan akun, dan penanganan kegagalan.

**Tidak termasuk:**

- Berbagi data kesehatan, mood, atau tidur. Itu tetap lewat API kemitraan yang sudah ada dan butuh persetujuan pengguna sendiri.
- Pengganti login lokal. Login dengan email dan kata sandi di tiap aplikasi tetap berjalan seperti sekarang.
- Penyedia login pihak luar (Google dan sebagainya).

## Istilah dan prinsip

Setiap kelompok berperan sebagai **penerbit** (membuat token untuk penggunanya) dan **penerima** (memeriksa token dari dua kelompok lain). Hasilnya tiga penerbit dan enam hubungan kepercayaan, tiap hubungan memakai kunci publik penerbitnya.

| Istilah | Arti |
| --- | --- |
| Penerbit (`iss`) | Aplikasi yang menandatangani token: `teduh`, `healthify`, atau `tidurku`. |
| Penerima (`aud`) | Aplikasi tujuan token. Token untuk satu penerima ditolak penerima lain. |
| Token jaminan | JWT singkat berisi "pengguna ini sudah login di aplikasi penerbit". Bukan token masuk. |
| Token masuk | Token milik penerima sendiri (format bebas) yang dikembalikan setelah token jaminan diterima. |
| Tautan identitas | Catatan di penerima: pengguna `sub` dari penerbit `iss` = akun lokal nomor sekian. |

**Prinsip yang mengikat:**

1. **Kata sandi tidak pernah berpindah** antar aplikasi, dalam bentuk apa pun.
2. **Tiap penerima tetap berhak menolak.** Token yang sah tidak otomatis berarti akses penuh.
3. **Tiap aplikasi tetap bisa dipakai tanpa dua lainnya.** Federasi hanya jalan tambahan.
4. **Kunci rahasia tidak dibagi.** Yang dibagi hanya kunci publik.

## Alur masuk

Contoh: pengguna login di aplikasi A, lalu membuka aplikasi B. Berlaku sama untuk setiap pasangan dari ketiga aplikasi.

1. Pengguna login di aplikasi A dengan cara biasa.
2. Aplikasi A (klien ponsel) meminta token jaminan ke server A: `POST /auth/federation-token` dengan `audience: "B"`, memakai sesi login A.
3. Server A memeriksa bahwa pengguna sudah login, lalu menandatangani token jaminan (masa berlaku 120 detik).
4. Klien mengirim token itu ke server B: `POST /auth/federated`.
5. Server B memeriksa tanda tangan, penerima, masa berlaku, dan pemakaian tunggal (lihat bagian keamanan).
6. Server B mencari tautan identitas. Ada: langsung beri token masuk B. Belum ada: terapkan aturan menyambungkan akun.
7. Klien menyimpan token masuk B. Pengguna melihat layar B tanpa login ulang.

Penukaran dilakukan **sekali saat login dan sekali tiap token masuk B kedaluwarsa**, bukan di setiap permintaan. Federasi hanya jalan bila pengguna sudah menautkan aplikasi B di aplikasi A (persetujuan eksplisit).

## Format token jaminan

Token berupa JWT bertanda tangan asimetris **EdDSA (Ed25519)**. Header wajib memuat `alg: "EdDSA"` dan `kid` (id kunci). Algoritma lain, termasuk `none` dan HS256, ditolak.

| Klaim | Wajib | Isi |
| --- | --- | --- |
| `iss` | ya | `teduh`, `healthify`, atau `tidurku` |
| `aud` | ya | Penerima yang dituju, satu nilai |
| `sub` | ya | Id pengguna di aplikasi penerbit, sebagai teks |
| `email` | ya | Email dalam huruf kecil, tanpa spasi |
| `email_verified` | ya | `true` hanya bila penerbit sudah memverifikasi emailnya |
| `name` | tidak | Nama tampilan |
| `iat` | ya | Waktu dibuat (detik) |
| `exp` | ya | `iat` + 120 detik, tidak boleh lebih |
| `jti` | ya | Id unik acak, minimal 128 bit |

Contoh isi (payload):

```json
{
  "iss": "teduh",
  "aud": "healthify",
  "sub": "42",
  "email": "uji@teduh.example",
  "email_verified": true,
  "iat": 1790000000,
  "exp": 1790000120,
  "jti": "7f3c9e0a5b1d4e2f8a6c0d9b3e5f7a21"
}
```

Tidak ada data kesehatan, mood, atau tidur di dalam token. Klaim lain di luar tabel diabaikan oleh penerima.

## Kunci dan penerbitan

Tiap kelompok membuat pasangan kunci Ed25519 sendiri. Kunci privat tidak pernah keluar dari server penerbit dan tidak pernah masuk repositori.

- **Kunci publik** disajikan di `GET /.well-known/jwks.json` pada alamat dasar API masing-masing (format JWKS standar, tiap kunci punya `kid`).
- **Penerima** mengambil JWKS penerbit saat pertama dibutuhkan, menyimpannya maksimal 10 menit, dan mengambil ulang bila menemukan `kid` yang belum dikenal.
- **Rotasi:** ganti kunci minimal tiap 12 bulan, atau segera bila dicurigai bocor. Kunci lama tetap ada di JWKS selama 7 hari agar token yang sudah terbit tidak gagal.
- **Alamat dasar** yang dipakai: Teduh `https://teduh.stei.site/api`, Healthify `https://healthify.stei.site/api`, TidurKu `https://nomtan.stei.fun/api`. Perubahan alamat diumumkan ke dua kelompok lain minimal 7 hari sebelumnya.

## Kontrak endpoint

Setiap kelompok wajib menyediakan empat endpoint berikut, dengan nama dan bentuk yang sama, dan mendokumentasikannya di OpenAPI masing-masing.

| Endpoint | Auth | Fungsi |
| --- | --- | --- |
| `GET /.well-known/jwks.json` | publik | Kunci publik penerbit. |
| `POST /auth/federation-token` | token masuk pengguna | Menerbitkan token jaminan untuk penerima tertentu. |
| `POST /auth/federated` | token jaminan | Menukar token jaminan dengan token masuk lokal. |
| `DELETE /auth/federation/link` | token masuk pengguna | Memutus tautan identitas milik pengguna itu. |

**Menerbitkan token jaminan**

```json
POST /auth/federation-token
{ "audience": "healthify" }

200 { "token": "<jwt>", "expiresIn": 120 }
```

`audience` hanya boleh `teduh`, `healthify`, atau `tidurku`, dan tidak boleh sama dengan penerbit sendiri.

**Menukar token jaminan**

```json
POST /auth/federated
{ "token": "<jwt>" }

200 { "accessToken": "<token masuk lokal>", "expiresIn": 86400,
      "user": { "id": "...", "email": "..." }, "created": false, "linked": true }

409 { "error": { "code": "LINK_REQUIRES_PASSWORD", "message": "..." } }
```

Bentuk token masuk lokal dibebaskan, asalkan dipakai sama seperti hasil login biasa di aplikasi itu. Bentuk galat mengikuti `{ "error": { "code", "message", "details" } }` seperti yang dipakai sekarang.

## Aturan menyambungkan akun

Penerima memutuskan sendiri lewat urutan berikut. Aturan ini mencegah orang mengambil alih akun korban dengan mendaftar memakai email korban di aplikasi lain.

1. **Tautan identitas sudah ada** (`iss` + `sub` dikenal): beri token masuk.
2. **Belum ada tautan, tidak ada akun lokal dengan email itu:** buat akun baru otomatis, tanpa kata sandi, tandai `created: true`. Pengguna boleh mengatur kata sandi nanti lewat "atur kata sandi" atau "lupa kata sandi".
3. **Belum ada tautan, ada akun lokal dengan email itu:**
   - Bila `email_verified` di token **true** **dan** email akun lokal itu juga sudah terverifikasi (atau pernah dipakai login): sambungkan otomatis.
   - Selain itu: balas `409 LINK_REQUIRES_PASSWORD`. Aplikasi meminta kata sandi akun lokal **sekali**, lalu menyambungkan. Setelah itu otomatis.
4. **Satu akun lokal hanya boleh tertaut ke satu `sub` per penerbit.** Bila sudah tertaut ke `sub` lain: tolak dengan `409 LINK_CONFLICT`.

Penerbit hanya boleh mengirim `email_verified: true` bila ia benar-benar memverifikasi email lewat tautan atau kode. Cara memverifikasi email dijelaskan di bagian "Panduan verifikasi email" dan wajib sama di ketiga aplikasi.

## Panduan verifikasi email (wajib di ketiga aplikasi)

Karena `email_verified: true` menentukan penyambungan otomatis, ketiga kelompok wajib membuat verifikasi email dengan cara yang sama. Panduan ini cukup untuk dikerjakan tanpa pengalaman sebelumnya.

**1. Perubahan di basis data (tabel pengguna)**

| Kolom | Tipe | Isi |
| --- | --- | --- |
| `email_verified_at` | waktu, boleh kosong | Kosong = belum terverifikasi. Terisi = saat verifikasi berhasil. |

Tabel baru `email_verifications`:

| Kolom | Isi |
| --- | --- |
| `user_id` | Pengguna pemilik kode |
| `token_hash` | Hash SHA-256 dari token. **Token asli tidak disimpan.** |
| `email` | Email yang diverifikasi (supaya ganti email membatalkan token lama) |
| `expires_at` | 24 jam sejak dibuat |
| `used_at` | Terisi saat dipakai; token hanya berlaku sekali |

**2. Alur**

1. Saat daftar (atau ganti email), buat token acak minimal 32 byte (hex atau base64url), simpan hash-nya, kirim token asli ke email pengguna.
2. Pengguna menekan tautan atau memasukkan kode. Server menghitung hash token, mencari barisnya, lalu memeriksa belum kedaluwarsa, belum dipakai, dan `email` masih sama dengan email akun.
3. Bila lolos: isi `used_at` dan `email_verified_at`. Bila tidak: balas `400 VERIFICATION_INVALID`.
4. Pengguna yang belum terverifikasi **tetap bisa memakai aplikasi** (jangan dikunci), tetapi token jaminan yang diterbitkan untuknya memuat `email_verified: false`.

**3. Endpoint yang disediakan tiap kelompok**

| Endpoint | Auth | Fungsi |
| --- | --- | --- |
| `POST /auth/email/verify/request` | token masuk | Kirim ulang email verifikasi. Maksimal 3 kali per jam per pengguna. |
| `POST /auth/email/verify` | publik | Isi `{ "token": "..." }`; menandai email terverifikasi. |

Balasan `request` selalu `202` dengan pesan yang sama, apa pun keadaannya.

**4. Mengirim email (pilih satu, tidak perlu rumit)**

- **Disarankan:** layanan kirim email dengan paket gratis (Resend, Brevo, atau Gmail SMTP dengan kata sandi aplikasi). Simpan kuncinya di variabel lingkungan, bukan di repositori.
- **Untuk pengembangan:** bila kunci belum ada, cetak tautan verifikasi di log server (hanya saat `NODE_ENV` bukan produksi) agar bisa diuji tanpa email sungguhan.
- Tautan memakai alamat yang dibuka pengguna, misalnya halaman web sederhana atau tautan dalam (deep link) ke aplikasi. Bila belum ada, kode 6 digit yang diketik di aplikasi juga boleh; aturannya sama (hash, 24 jam, sekali pakai, batasi percobaan).

**5. Aturan keamanan khusus verifikasi**

- Token acak dari generator yang aman (`crypto.randomBytes`), bukan angka urut atau tebakan.
- Simpan hash, bukan token. Jangan catat token di log produksi.
- Batasi percobaan memasukkan kode: 5 kali per kode, lalu hangus.
- Ganti email = `email_verified_at` dikosongkan dan token lama dibatalkan.
- Akun yang lahir lewat federasi (tanpa pendaftaran lokal) dianggap **belum terverifikasi** di penerima, kecuali pengguna memverifikasinya di sana.

**6. Uji yang wajib lolos**

- Token benar menandai terverifikasi; dipakai kedua kali ditolak.
- Token kedaluwarsa, token salah, token dari email lama setelah ganti email: semuanya ditolak.
- Token jaminan memuat `email_verified: true` hanya bila `email_verified_at` terisi.

## Aturan keamanan

Penerima wajib memeriksa semua poin ini sebelum memberi token masuk. Satu saja gagal, token ditolak.

**Pemeriksaan token (penerima)**

1. Hanya lewat HTTPS.
2. `alg` harus `EdDSA`; tanda tangan valid terhadap kunci publik penerbit dengan `kid` yang cocok.
3. `iss` adalah salah satu dari dua penerbit lain, bukan aplikasi sendiri.
4. `aud` sama persis dengan nama aplikasi penerima.
5. `exp` belum lewat dan `exp - iat` tidak lebih dari 120 detik. Toleransi selisih jam 60 detik.
6. `jti` belum pernah dipakai: simpan `jti` selama 5 menit dan tolak bila muncul lagi.
7. `email` berbentuk email yang sah, dan `sub` tidak kosong.

**Aturan umum (semua)**

- Token jaminan tidak boleh ditulis ke log, analitik, atau pesan galat.
- `POST /auth/federated` dibatasi laju: maksimal 10 permintaan per menit per alamat IP dan per `sub`.
- Server hanya menerbitkan token jaminan untuk pengguna yang sedang punya sesi sah, dan hanya bila pengguna sudah menautkan aplikasi tujuan di aplikasi penerbit.
- Kunci privat disimpan di variabel lingkungan atau secret manager, tidak di repositori. Bila bocor, rotasi dan kabari dua kelompok lain dalam 24 jam.
- Token masuk lokal tidak boleh bisa dipakai untuk menerbitkan token masuk yang lebih lama dari aslinya.

## Privasi dan penghapusan akun

- **Data yang boleh berpindah lewat federasi:** `sub`, `email`, `email_verified`, dan nama tampilan. Tidak ada yang lain.
- **Persetujuan:** pengguna harus memilih sendiri "Tautkan ke Healthify" atau "Tautkan ke TidurKu" di aplikasi, dengan penjelasan data apa yang dipakai. Tanpa itu, server tidak menerbitkan token jaminan.
- **Memutus tautan:** pengguna bisa memutus kapan saja lewat `DELETE /auth/federation/link`. Penerima menghapus tautan identitas, tetapi akun lokalnya tetap ada.
- **Menghapus akun:** bila pengguna menghapus akunnya di satu aplikasi, aplikasi itu memberi tahu dua lainnya lewat `DELETE /auth/federation/link` (bila pengguna menyetujuinya), dan menghapus semua tautan identitasnya sendiri. Penghapusan akun di aplikasi lain tidak otomatis, karena datanya milik aplikasi itu.
- **Data uji:** selama masa pengembangan, hanya akun uji yang dipakai. Jangan kirim data pribadi asli.

## Kode kesalahan dan perilaku saat gagal

Semua galat memakai bentuk `{ "error": { "code", "message", "details" } }`. Pesan galat tidak boleh membocorkan apakah sebuah email terdaftar.

| Status | `code` | Kapan |
| --- | --- | --- |
| 400 | `INVALID_REQUEST` | Badan permintaan salah bentuk. |
| 401 | `TOKEN_INVALID` | Tanda tangan, `alg`, `iss`, `aud`, atau `exp` tidak lolos. |
| 401 | `TOKEN_REPLAYED` | `jti` sudah pernah dipakai. |
| 403 | `NOT_LINKED` | Pengguna belum menautkan aplikasi tujuan (saat menerbitkan token). |
| 409 | `LINK_REQUIRES_PASSWORD` | Ada akun lokal; minta kata sandi sekali untuk menyambungkan. |
| 409 | `LINK_CONFLICT` | Akun lokal sudah tertaut ke pengguna lain dari penerbit yang sama. |
| 429 | `RATE_LIMITED` | Terlalu sering mencoba. |
| 503 | `ISSUER_UNAVAILABLE` | Penerima tidak bisa mengambil JWKS penerbit. |

**Perilaku aplikasi:** bila federasi gagal, pengguna tetap bisa memakai aplikasi yang sedang dibuka. Layar aplikasi tujuan menampilkan tombol masuk biasa dengan pesan singkat, tanpa menghentikan seluruh aplikasi.

## Lingkungan uji dan akun uji bersama

- Setiap kelompok menyediakan satu server uji dengan endpoint pada bagian kontrak, memakai kunci uji yang terpisah dari kunci produksi.
- Akun uji bersama: email yang sama di ketiga aplikasi (usulan: `uji@teduh.example`), **kata sandi dibagikan lewat pesan pribadi, bukan di dokumen ini**.
- Skenario uji yang wajib lolos di tiap pasangan aplikasi:
  1. Akun baru lewat federasi (belum ada di penerima).
  2. Akun lama, email terverifikasi di kedua sisi: tersambung otomatis.
  3. Akun lama, email belum terverifikasi: `409 LINK_REQUIRES_PASSWORD`, lalu tersambung setelah kata sandi benar.
  4. Token kedaluwarsa, token dipakai dua kali, `aud` salah, tanda tangan salah, `alg: none`.
  5. Pemutusan tautan, lalu mencoba federasi lagi tanpa persetujuan: `403 NOT_LINKED`.
- Hasil uji dicatat di satu tabel bersama (pasangan, skenario, lolos atau tidak, tanggal).

## Daftar periksa per kelompok

Pekerjaan yang sama untuk ketiga kelompok. Centang bila selesai dan sudah lolos uji.

**Tiap kelompok (Teduh, Healthify, TidurKu)**

- [ ] Membuat pasangan kunci Ed25519 dan menyajikan `/.well-known/jwks.json`.
- [ ] Endpoint `POST /auth/federation-token` (menerbitkan token jaminan).
- [ ] Endpoint `POST /auth/federated` dengan semua pemeriksaan keamanan.
- [ ] Penyimpanan `jti` (5 menit) dan tabel tautan identitas (`iss`, `sub`, id akun lokal).
- [ ] Aturan menyambungkan akun, termasuk `LINK_REQUIRES_PASSWORD`.
- [ ] Endpoint `DELETE /auth/federation/link` dan pemutusan saat akun dihapus.
- [ ] Verifikasi email`  sesuai panduan (kolom, tabel token, dua endpoint, pengiriman email, uji) `.
- [ ] Pembatasan laju pada `/auth/federated`.
- [ ] Dokumentasi di OpenAPI dan lolos semua skenario uji.

**Tambahan khusus aplikasi**

- [ ] Teduh: layar persetujuan "Tautkan ke Healthify" dan "Tautkan ke TidurKu", lalu penukaran token otomatis setelah login dan saat token kedaluwarsa.
- [ ] Healthify dan TidurKu: tombol atau alur yang sama di aplikasi masing-masing, dan alur "atur kata sandi" untuk akun yang lahir lewat federasi.
- [ ] Bila sebuah aplikasi tidak punya antarmuka mobile, cukup sisi server dan klien yang memanggilnya.

## Keputusan yang masih terbuka

Hal berikut perlu disepakati ketiga kelompok sebelum menulis kode. Isi kolom "Keputusan" setelah bersepakat.

| Pertanyaan | Usulan | Keputusan |
| --- | --- | --- |
| Algoritma tanda tangan | EdDSA (Ed25519). Bila library salah satu tim tidak mendukung, RS256 dengan kunci 2048 bit ke atas. | Disetujui sesuai usulan |
| Masa berlaku token jaminan | 120 detik | Disetujui sesuai usulan |
| Penyimpanan `jti` | 5 menit, di memori atau tabel kecil | Disetujui sesuai usulan |
| Verifikasi email di tiap aplikasi | `Wajib dibuat di ketiganya sesuai panduan verifikasi email` | Disetujui sesuai usulan |
| Penautan manual atau otomatis setelah login | Pengguna menautkan sekali lewat layar persetujuan | Disetujui sesuai usulan |
| Siapa mengelola dokumen ini | Satu perwakilan per kelompok; perubahan lewat komentar dan disetujui ketiganya | Disetujui sesuai usulan |

Usulan jadwal (tanggal diisi setelah disepakati): kesepakatan dokumen, lalu endpoint di server uji, lalu uji silang antar pasangan, lalu klien di aplikasi, lalu rilis.

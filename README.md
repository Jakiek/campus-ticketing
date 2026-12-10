# Campus Facility Ticketing on AWS (Track B: Containers)

Proyek akhir individu Cloud Computing: REST API pelaporan kerusakan fasilitas kampus (`ticket-service`, FastAPI) yang berjalan di **Docker pada Amazon EC2**, image disimpan di **Amazon ECR**, dan data disimpan di **Amazon RDS for MySQL** (koneksi TLS terverifikasi), di **AWS Academy Learner Lab** (us-east-1).

Video demo: https://youtu.be/C5MyzcYAndg

## Masalah yang diselesaikan

Mahasiswa dan staf melaporkan kerusakan fasilitas kampus (AC, listrik, jaringan, proyektor, furnitur) sebagai **tiket**. Teknisi memperbarui status tiket sampai selesai. Selama ini laporan masuk lewat chat atau lisan, sehingga mudah hilang dan tidak bisa dilacak.

## Arsitektur as-built

![Arsitektur](docs/architecture.png)

**Alur request (1 → 3).** Pengguna mengirim HTTP ke IP publik EC2 port 8080. Security group hanya mengizinkan IP pemilik, sehingga klien dari IP lain mengalami timeout (diuji dari EC2 ke IP publiknya sendiri, karena AWS CloudShell diblokir lab). Port host 8080 diteruskan Docker ke port 8000 di container `ticket-service`. Aplikasi memvalidasi input (pydantic), lalu membaca/menulis ke RDS MySQL `supplierdb` (database `campus_ticketing`) lewat port 3306 dengan TLS yang diverifikasi terhadap CA bundle RDS. Respons JSON kembali ke pengguna (200/201/204, 404, 422). Jika RDS tidak terjangkau, `/health` menjawab 503 `degraded`, tanpa container crash.

**Alur deploy (A → D).** A: `git clone` repo GitHub di EC2 (lewat EC2 Instance Connect). B: `docker build` image `ticket-service:v2`. C: `docker push` ke repo ECR privat `ticket-service` memakai kredensial sesi lab sementara. D: `docker pull` dari ECR lalu `docker run --env-file ~/ticket-service.env` (restart policy `unless-stopped`). Kredensial dihapus setelah push/pull. GitHub Actions menjalankan unit test pada setiap push.

## Layanan AWS yang digunakan

| Service | Peran | Konfigurasi | Alasan & trade-off |
|---|---|---|---|
| **Amazon EC2** | Menjalankan container API | `MonolithicAppServer` (instance bawaan lab), t2.micro, Ubuntu 20.04, IP privat 10.16.10.197, tanpa IAM instance role | Dipakai karena `ec2:RunInstances` diblokir lab. **Trade-off:** satu instance = *single point of failure*; tanpa ALB/Auto Scaling (butuh instance baru), jadi tidak ada failover atau scale-out otomatis. t2.micro (1 vCPU, 1 GB RAM) cukup untuk beban demo, bukan produksi. Pemulihan hanya lewat restart policy Docker. |
| **Docker (di EC2)** | Packaging dan runtime aplikasi | Image `ticket-service` (Python 3.12-slim, FastAPI, uvicorn), user non-root uid 1001, HEALTHCHECK, port 8080 → 8000, `--restart unless-stopped`, env file `~/ticket-service.env` | Image yang sama berjalan di laptop, EC2, dan dari ECR (reproducible); rahasia tidak masuk image. **Trade-off:** orkestrasi manual (tanpa ECS/EKS): deploy dan rollback dilakukan dengan skrip, tidak ada rolling update, ada downtime singkat saat container diganti. ECS tidak dipilih karena layanan orkestrasi/instance baru dibatasi lab dan karena skala proyek kecil. |
| **Amazon ECR** | Registry image privat | Repo `ticket-service`, tag `v1` (Week 12), `v2` (final), `latest`; Mutable, enkripsi AES-256 | Penyimpanan image terkelola yang terintegrasi dengan IAM dan dekat dengan EC2. **Trade-off:** tag Mutable berarti `latest` dan `v2` bisa tertimpa (tag immutable lebih aman); biaya penyimpanan kecil tetapi tidak nol. Docker Hub publik tidak dipilih agar image tetap privat. |
| **Amazon RDS for MySQL** | Penyimpanan data tiket | Instance `supplierdb` milik lab, MySQL Community 8.4.11, db.t3.micro, single-AZ us-east-1a, tidak publik (diverifikasi di F15c). Database `campus_ticketing`, tabel `tickets`, user `ticket_app` (hanya `SELECT, INSERT, UPDATE, DELETE`, `REQUIRE SSL`) | Data terpisah dari instance aplikasi: container/EC2 bisa dibuang tanpa kehilangan data, dan skema relasional cocok untuk tiket. **Trade-off:** single-AZ db.t3.micro berarti **tanpa failover Multi-AZ** (gangguan AZ = layanan down); **automated backup di instance lab ini Disabled** (0 snapshot, F15e), sehingga tidak ada point-in-time recovery, dan data hanya aman selama instance lab utuh; instance dibagi dengan database lab lain (`COFFEE`, `inventory`, tidak disentuh) sehingga kapasitas bersama dan kami tidak mengatur konfigurasi instance. SQLite di Docker volume (Week 12) lebih sederhana dan gratis tetapi mengikat data ke satu instance/volume. DynamoDB diblokir lab. |
| **VPC + Security Group** | Isolasi jaringan dan firewall | LabVPC, Public Subnet1, SG lab: 22 dan 80 dari lab, **8080 hanya dari IP pemilik** (blokir IP lain terbukti di F13); RDS tidak publik (diverifikasi di F15c) dan `DBSecurityGroup` hanya menerima 3306 dari SG EC2 (F15d1 sampai F15d3) | Port aplikasi tidak terbuka ke internet. **Trade-off:** pembatasan ke satu IP aman tetapi harus diperbarui bila IP berubah, dan pengguna lain tidak bisa mengakses; EC2 berada di public subnet (bukan private + NAT/ALB) karena struktur VPC dikelola lab. |
| **IAM (kredensial sesi lab)** | Autentikasi push/pull ECR | Kredensial sementara AWS Academy di `~/.aws/credentials`, hanya saat push/pull, lalu dihapus bersama `docker logout` | EC2 tidak punya instance profile, jadi satu-satunya cara ke ECR adalah kredensial sesi. **Trade-off:** manual dan kedaluwarsa tiap sesi (tidak bisa otomatisasi CI/CD ke ECR); kelebihannya tidak ada kredensial jangka panjang tersimpan. |

## Keputusan desain & alternatif

| Topik | Rencana Week 12 | Final (as-built) | Alasan |
|---|---|---|---|
| Penyimpanan | SQLite di Docker volume `ticket-data` | Amazon RDS MySQL (SQLAlchemy Core; SQLite tetap jadi fallback lokal) | Data lepas dari siklus hidup container/instance; lebih dekat ke arsitektur produksi (backup otomatis tersedia bila diaktifkan; di lab ini Disabled). |
| Compute | EC2 + Docker, lalu pindah ke ECS + ALB | EC2 + Docker saja | Lab memblokir `RunInstances` (tidak bisa membuat instance untuk ALB/ASG) dan menyediakan EC2 bawaan; ECS tidak dipakai agar tetap sederhana dan dapat diverifikasi. |
| Serverless (Lambda + DynamoDB) | Dipertimbangkan sebagai alternatif | Tidak dipakai | Lambda dan DynamoDB diblokir kebijakan lab (lihat `docs/DEPLOYMENT.md`). |
| Database | Amazon RDS | RDS `supplierdb` milik lab, dengan database dan user sendiri | Instance disediakan lab (kami tidak membuatnya); database terpisah + user least-privilege menjaga isolasi dari database lab lain. |
| `notification-service` | Service kedua (SNS email) di Week 13 | **Tidak dibangun** (future work) | Keterbatasan lingkup dan waktu; SNS kemungkinan juga diblokir lab sehingga fitur tidak bisa diverifikasi. Folder dan rancangannya dipertahankan di `notification-service/README.md`. |
| CI/CD | GitHub Actions build + push ke ECR | GitHub Actions hanya menjalankan unit test | EC2 tidak punya IAM role dan kredensial lab berganti tiap sesi, jadi push ke ECR dilakukan manual dengan skrip. |

## Endpoint API (`ticket-service` v2)

| Method | Path | Sukses | Error |
|---|---|---|---|
| `POST` | `/tickets` | 201 + tiket baru | 422 validasi |
| `GET` | `/tickets` (filter `?status=&category=`) | 200 `{count, items}` | 422 filter tidak valid |
| `GET` | `/tickets/{id}` | 200 | 404 · 422 id bukan integer |
| `PUT` | `/tickets/{id}`, mis. `{"status":"IN_PROGRESS","assignee":"Pak Budi"}` | 200 + tiket terbaru | 400 body kosong · 404 · 422 |
| `DELETE` | `/tickets/{id}` | 204 | 404 |
| `GET` | `/health` | 200 `{"status":"ok","service","version":"v2","container","database":"mysql","db_tls_cipher","tickets":<jumlah>}` | 503 `{"status":"degraded",...,"error"}` bila RDS tidak terjangkau |
| `GET` | `/docs` | Swagger UI | n/a |

## Data model: `Ticket`

Tabel `tickets` di database `campus_ticketing` (skema: [`db/schema.sql`](db/schema.sql)).

| Field | Tipe | Aturan |
|---|---|---|
| `ticketId` | INTEGER | Primary key, auto increment |
| `title` | TEXT | Wajib, 3–120 karakter |
| `description` | TEXT | Opsional |
| `category` | ENUM | `AC`, `LISTRIK`, `JARINGAN`, `PROYEKTOR`, `FURNITUR`, `LAINNYA` |
| `location` | TEXT | Wajib, mis. "Gedung SGLC, Ruang 2.3" |
| `reporterName`, `reporterEmail` | TEXT | Wajib, email tervalidasi |
| `priority` | ENUM | `LOW`, `MEDIUM` (default), `HIGH` |
| `status` | ENUM | `OPEN` (default) → `IN_PROGRESS` → `RESOLVED` → `CLOSED` |
| `assignee` | TEXT | Teknisi yang menangani |
| `createdAt`, `updatedAt` | TEXT (ISO 8601) | Otomatis |

## Keamanan

- **TLS ke database terverifikasi** (`VERIFY_IDENTITY`): CA bundle global RDS dimasukkan ke image; cipher yang terpantau `TLS_AES_256_GCM_SHA384` (tampil di `/health`).
- **`REQUIRE SSL`** pada user `ticket_app`: login tanpa TLS ditolak (ERROR 1045).
- **Least privilege di database:** `ticket_app` hanya `SELECT, INSERT, UPDATE, DELETE` pada `campus_ticketing.*` (tanpa CREATE/DROP/ALTER, tanpa akses ke database lab lain). Skema dibuat oleh admin.
- **Rahasia hanya di `~/ticket-service.env`** (chmod 600, di luar repo), disuntikkan lewat `--env-file`; tidak ada di git maupun di image. `.env.example` hanya berisi placeholder.
- **Container non-root** (uid 1001) dengan HEALTHCHECK.
- **Security group EC2** (`Ec2AppNodeSecurityGroup`): 8080 hanya dari IP pemilik (`/32`, F14b). Port 22 (SSH) dan 80 terbuka ke 0.0.0.0/0 sebagai bawaan lab. **Trade-off:** 22 dipertahankan karena EC2 Instance Connect berbasis browser membutuhkannya (lebih aman bila dibatasi ke rentang IP Instance Connect atau memakai SSM); 80 adalah aplikasi Node.js bawaan lab.
- **RDS tidak publik (terverifikasi):** konsol menampilkan "Internet access gateway: Disabled" (F15c); dari luar AWS, `dig +short <endpoint>` me-resolve ke IP privat `10.16.30.155` dan probe TCP ke 3306 dari internet gagal.
- **Pengetatan `DBSecurityGroup` (temuan dan perbaikan):** aturan bawaan lab mengizinkan MySQL 3306 dari `0.0.0.0/0` (F15d1). RDS memang tidak terjangkau dari internet, tetapi host mana pun di LabVPC bisa mencapai database. Aturan diganti menjadi 3306 dengan source SG EC2 `sg-0f3affef7888ed52d`, deskripsi "MySQL hanya dari EC2 app" (F15d2; konsol mewajibkan hapus lalu tambah karena aturan CIDR tidak bisa diubah menjadi referensi SG). Verifikasi: container di-restart agar membuat koneksi DB baru (SG bersifat stateful), `/health` kembali `status ok`, `database mysql`, cipher `TLS_AES_256_GCM_SHA384` (F15d3). Ini penerapan least privilege di lapisan jaringan.
- **Risiko tercatat, backup:** automated backup RDS **Disabled**, backup window Disabled, 0 snapshot (F15e; konfigurasi lab, tidak ada snapshot yang dibuat). Artinya tidak ada point-in-time recovery. Di akun nyata: aktifkan automated backup (misalnya retensi 7 hari) dan Multi-AZ.
- **Kredensial lab dihapus** setelah push/pull ECR (`rm ~/.aws/credentials`, `docker logout`); EC2 tanpa IAM role.
- **Query berparameter** lewat SQLAlchemy Core (SQL injection tersimpan sebagai teks biasa) dan **validasi pydantic** (input tidak valid menghasilkan 422, bukan 500).

## Langkah deployment

Ringkasan; versi lengkap ada di [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

1. **Setup database (sekali, sebagai admin, lewat TLS)** dari EC2. Ganti `CHANGE_ME` di `db/create-app-user.sql` dengan password asli (jangan di-commit):
   ```bash
   curl -sO https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
   H=supplierdb.csp3bn4afy4i.us-east-1.rds.amazonaws.com
   mysql -h $H -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem < db/create-app-user.sql
   mysql -h $H -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem < db/schema.sql
   ```
2. **Buat env file** di luar repo:
   ```bash
   cp .env.example ~/ticket-service.env && chmod 600 ~/ticket-service.env
   nano ~/ticket-service.env     # isi DB_PASSWORD milik ticket_app
   ```
3. **Clone repo** di EC2 (setelah Docker terpasang, lihat DEPLOYMENT.md):
   ```bash
   git clone https://github.com/Jakiek/campus-ticketing.git && cd campus-ticketing
   ```
4. **Build dan jalankan v2:** `./scripts/build-and-run.sh`
5. **Smoke test:** `./scripts/smoke-test.sh` (harapan: 200, 201, 200, 200, 200, 204, 404).
6. **Push ke ECR** (tempel kredensial sesi lab ke `~/.aws/credentials` dulu): `./scripts/push-to-ecr.sh v2`
7. **Deploy ulang dari ECR:** `./scripts/run-from-ecr.sh v2`
8. **Hapus kredensial:** `rm ~/.aws/credentials && docker logout <account>.dkr.ecr.us-east-1.amazonaws.com`

## Pengujian

Semua skenario sudah dijalankan langsung di AWS; bukti konsol (F14 sampai F15e) sudah lengkap. Catatan metode: AWS CloudShell ditolak lab ("Unable to create the environment… insufficient permissions"), sehingga uji blokir IP lain dilakukan dari EC2 ke IP publiknya sendiri.

| Skenario | Cara | Hasil yang diharapkan | Hasil aktual | Status | Bukti |
|---|---|---|---|---|---|
| Koneksi TLS EC2 → RDS | `mysql --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem` dari EC2 | Terhubung, cipher TLS aktif | Terhubung dengan `VERIFY_IDENTITY`, cipher `TLS_AES_256_GCM_SHA384` | PASS | F01 |
| Hak akses user + login tanpa TLS | `SHOW GRANTS FOR ticket_app`; login tanpa TLS | Hanya SELECT/INSERT/UPDATE/DELETE di `campus_ticketing.*`; login tanpa TLS ditolak | Grants sesuai; tanpa TLS ditolak (ERROR 1045) | PASS | F02a, F02b |
| Build dan run v2 terhubung ke RDS | `./scripts/build-and-run.sh` | Container berjalan; `/health` 200 dengan `database: mysql` dan `db_tls_cipher` | Container v2 berjalan, `/health` melaporkan `mysql` dan cipher `TLS_AES_256_GCM_SHA384` | PASS | F03 |
| CRUD smoke test terhadap RDS | `./scripts/smoke-test.sh` | 200, 201, 200, 200, 200, 204, 404 | 200, 201, 200, 200, 200, 204, 404 | PASS | F04 |
| Push v2 ke ECR dan deploy ulang dari ECR | `./scripts/push-to-ecr.sh v2`; `./scripts/run-from-ecr.sh v2` | Tag `v2` ada di ECR; container berjalan dari image ECR | `v2` dan `latest` (62,5 MB, digest `sha256:57b1c8e2…`) ada di ECR bersama `v1`; image lokal dihapus, di-pull ulang dari ECR, `/health` 200 dengan `mysql` + TLS; kredensial lab lalu dihapus (`docker logout`, `rm ~/.aws/credentials`) | PASS | F05, F06, F07, F07b |
| Akses publik via Swagger | Browser ke `http://<ip-publik>:8080/docs` dari IP pemilik | Swagger UI tampil | Dari browser di Mac pemilik, `http://52.7.212.195:8080/docs` tampil; `GET /tickets` → Execute → HTTP 200, `count: 1` (tiket id 2 dari uji persistensi). `curl` dari Mac ke `/health` juga 200 dengan `database: mysql` + cipher TLS | PASS | F08 |
| Persistensi data | `./scripts/test-persistence.sh` (hapus container, buat baru, baca tiket yang sama) | Tiket identik sebelum dan sesudah container diganti | Tiket id 2 (status `IN_PROGRESS`) dibuat; container `3bce9c124958` dihapus dan diganti container baru `e0d5d2e34f08` tanpa volume; `GET /tickets/2` mengembalikan JSON identik (5/5 PASS) | PASS | F09 |
| Recovery (a): crash proses | `./scripts/test-recovery.sh`: `kill -9` proses app di host | Restart policy Docker menjalankan ulang container, `/health` 200 | SIGKILL ke PID host; `RestartCount` 0 → 1, `/health` 200 lagi setelah ~3 detik, tiket uji tetap terbaca | PASS | F10 |
| Recovery (b): RDS tidak terjangkau | `./scripts/test-recovery.sh`: aturan iptables di DOCKER-USER menolak RDS:3306, lalu dihapus | `/health` 503 `degraded` saat gangguan, 200 lagi setelah aturan dihapus, tanpa restart container | Trafik ke RDS (10.16.30.155:3306) ditolak: `/health` 503 `degraded` (`OperationalError`), container tetap berjalan; setelah aturan dihapus `/health` 200 tanpa restart dan tiket tetap terbaca (7/7 PASS bersama skenario a) | PASS | F10 |
| Reboot EC2 | `./scripts/check-after-reboot.sh` sebelum dan sesudah `sudo reboot` | Container naik sendiri, `/health` 200, data tetap ada | Sebelum: uptime 1:28, container `ticket-service` (image `ticket-service:v2` dari ECR) Up 29 menit (healthy), restart policy `unless-stopped`, `/health` 200 `mysql` + TLS, 1 tiket (id 2). Setelah `sudo reboot`: boot 20:53:18 UTC, container start 20:53:28 (~10 detik setelah boot) tanpa perintah manual, Up 54 detik (healthy), container id sama `e0d5d2e34f08`, `/health` 200 `database: mysql`, `db_tls_cipher: TLS_AES_256_GCM_SHA384`, tiket id 2 masih ada; skrip mencetak `PASS service is healthy after boot` | PASS | F11a, F11b |
| Keamanan dan validasi input | `./scripts/test-security.sh` | Input salah menghasilkan 4xx (bukan 5xx), SQL injection tersimpan literal, container uid 1001, TLS aktif, tidak ada rahasia di git | 18/18 PASS: 6 input tidak valid → 422, PUT kosong → 400, id tak dikenal → 404; judul `x'); DROP TABLE tickets;--` tersimpan dan dikembalikan apa adanya, tabel tetap utuh; container uid 1001; `DB_PASSWORD` hanya dari `--env-file`; cipher `TLS_AES_256_GCM_SHA384`; tidak ada `.env`/`.pem` di git | PASS | F12 |
| Blokir IP lain | Dari EC2 ke IP publiknya sendiri (keluar via Internet Gateway, sumber = IP publik EC2, bukan IP pemilik): `curl --max-time 10 http://52.7.212.195:8080/health` | Timeout (SG memblokir) | `checkip.amazonaws.com` menampilkan sumber `52.7.212.195`; `curl: (28) Connection timed out after 10001 milliseconds`, exit code 28. Sebagai pembanding, IP pemilik mendapat 200 (F08). AWS CloudShell tidak bisa dipakai karena ditolak lab | PASS | F13 |
| Unit test dan CI | `python -m unittest discover -s tests -v`; GitHub Actions | 15 test lulus | Lokal: 15 test lulus. CI: commit `ebe7210` menampilkan "All checks have passed" (`test / unit-tests (push)` Successful dalam 22 detik) | PASS | F16 |
| Konsol AWS (EC2 dan RDS) | Konsol EC2 dan RDS | Instance dan database berjalan sesuai desain | EC2 `MonolithicAppServer` (i-07a41e78d4bdeae16) Running, t2.micro, us-east-1a, 2/2 status checks passed, IP publik 52.7.212.195, IP privat 10.16.10.197, LabVPC / Public Subnet1, tanpa IAM role. Inbound SG EC2: 8080 hanya dari IP pemilik `/32`; 22 dan 80 dari 0.0.0.0/0 (bawaan lab; 22 dipertahankan untuk EC2 Instance Connect, trade-off). RDS `supplierdb` Available, MySQL Community, db.t3.micro, us-east-1a, endpoint port 3306 | PASS | F14, F14b, F15a, F15b |
| RDS tidak publik | Konsol RDS tab Connectivity; dari luar AWS: `dig +short <endpoint>` dan probe TCP ke 3306 | Tidak dapat dijangkau dari internet | "Internet access gateway: Disabled", DB SG `DBSecurityGroup`; DNS endpoint me-resolve ke IP privat `10.16.30.155`; probe TCP 3306 dari internet gagal | PASS | F15c |
| Pengetatan SG database | Ganti aturan 3306 `0.0.0.0/0` dengan source SG EC2; `docker restart ticket-service && sleep 8 && curl -s localhost:8080/health` | Aplikasi tetap terhubung ke RDS lewat koneksi baru | Sebelum: 3306 dari `0.0.0.0/0` (F15d1). Sesudah: 3306 hanya dari `sg-0f3affef7888ed52d`, deskripsi "MySQL hanya dari EC2 app" (F15d2). `/health` `status ok`, `database mysql`, `db_tls_cipher TLS_AES_256_GCM_SHA384`, `tickets 1` (F15d3) | PASS | F15d1, F15d2, F15d3 |
| Status backup RDS | Konsol RDS, tab Maintenance & backups | (temuan, bukan uji lulus/gagal) | Automated backups Disabled, backup window Disabled, 0 snapshot. Konfigurasi lab; tidak ada snapshot dibuat. Risiko: tanpa point-in-time recovery; di akun nyata aktifkan retensi 7 hari + Multi-AZ | Tercatat (risiko) | F15e |

## Bukti (evidence)

Screenshot final disimpan di `docs/bukti-final/` (file ditambahkan setelah pengujian). Bukti Week 12 (B01 sampai B11) ada di [`docs/bukti-aws/`](docs/bukti-aws/) dan dirujuk di [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md#week-12-v1).

| ID | Bukti | File |
|---|---|---|
| F01 | Koneksi TLS EC2 → RDS (`VERIFY_IDENTITY`) | [F01_tls-ec2-ke-rds.png](docs/bukti-final/F01_tls-ec2-ke-rds.png) |
| F02a | `SHOW GRANTS` user `ticket_app` | [F02a_grants-ticket-app.png](docs/bukti-final/F02a_grants-ticket-app.png) |
| F02b | Login tanpa TLS ditolak (ERROR 1045) | [F02b_tanpa-tls-ditolak.png](docs/bukti-final/F02b_tanpa-tls-ditolak.png) |
| F03 | Build dan run v2 terhubung ke RDS | [F03_build-run-v2-rds.png](docs/bukti-final/F03_build-run-v2-rds.png) |
| F04 | Smoke test CRUD terhadap RDS | [F04_smoke-test-crud-rds.png](docs/bukti-final/F04_smoke-test-crud-rds.png) |
| F05 | Push v2 ke ECR | [F05_push-v2-ke-ecr.png](docs/bukti-final/F05_push-v2-ke-ecr.png) |
| F06 | Konsol ECR: image v2 | [F06_ecr-console-v2.png](docs/bukti-final/F06_ecr-console-v2.png) |
| F07 | Deploy ulang dari ECR | [F07_redeploy-dari-ecr.png](docs/bukti-final/F07_redeploy-dari-ecr.png) |
| F07b | Kredensial lab dihapus setelah push/pull | [F07b_hapus-kredensial.png](docs/bukti-final/F07b_hapus-kredensial.png) |
| F08 | Swagger UI via IP publik | [F08_swagger-ip-publik.png](docs/bukti-final/F08_swagger-ip-publik.png) |
| F09 | Uji persistensi | [F09_uji-persistensi.png](docs/bukti-final/F09_uji-persistensi.png) |
| F10 | Uji recovery (crash dan RDS tidak terjangkau) | [F10_uji-recovery.png](docs/bukti-final/F10_uji-recovery.png) |
| F11a | Sebelum reboot EC2 | [F11a_sebelum-reboot.png](docs/bukti-final/F11a_sebelum-reboot.png) |
| F11b | Setelah reboot EC2 | [F11b_setelah-reboot.png](docs/bukti-final/F11b_setelah-reboot.png) |
| F12 | Uji keamanan | [F12_uji-keamanan.png](docs/bukti-final/F12_uji-keamanan.png) |
| F13 | SG memblokir IP lain (EC2 → IP publiknya sendiri, timeout, exit 28) | [F13_sg-blokir-ip-lain.png](docs/bukti-final/F13_sg-blokir-ip-lain.png) |
| F14 | Konsol EC2 | [F14_console-ec2.png](docs/bukti-final/F14_console-ec2.png) |
| F15a | Konsol RDS: daftar database | [F15a_console-rds-list.png](docs/bukti-final/F15a_console-rds-list.png) |
| F15b | Konsol RDS: connectivity | [F15b_console-rds-connectivity.png](docs/bukti-final/F15b_console-rds-connectivity.png) |
| F14b | Inbound rules SG EC2 (8080 hanya dari IP pemilik) | [F14b_sg-ec2-inbound.png](docs/bukti-final/F14b_sg-ec2-inbound.png) |
| F15c | Konsol RDS: konektivitas, akses internet Disabled, DB SG | [F15c_rds-konektivitas-sg.png](docs/bukti-final/F15c_rds-konektivitas-sg.png) |
| F15d1 | `DBSecurityGroup` sebelum: 3306 dari 0.0.0.0/0 | [F15d1_sg-rds-sebelum.png](docs/bukti-final/F15d1_sg-rds-sebelum.png) |
| F15d2 | `DBSecurityGroup` sesudah: 3306 hanya dari SG EC2 | [F15d2_sg-rds-sesudah.png](docs/bukti-final/F15d2_sg-rds-sesudah.png) |
| F15d3 | `/health` OK setelah restart container (koneksi DB baru) | [F15d3_health-setelah-sg.png](docs/bukti-final/F15d3_health-setelah-sg.png) |
| F15e | Konsol RDS: automated backup Disabled, 0 snapshot | [F15e_rds-backup.png](docs/bukti-final/F15e_rds-backup.png) |
| F16 | GitHub Actions CI | [F16_github-actions-ci.png](docs/bukti-final/F16_github-actions-ci.png) |

Bukti Week 12 (v1): B01 sampai B11 di [`docs/bukti-aws/`](docs/bukti-aws/) (sesi lab, ECR, EC2, security group, build/run, smoke test, Swagger, push dan redeploy dari ECR).

## Menjalankan lokal

Tanpa `DB_HOST`, aplikasi memakai SQLite (fallback untuk pengembangan dan unit test).

```bash
cd ticket-service
pip install -r requirements.txt httpx
python -m unittest discover -s tests -v                       # 15 test
DB_PATH=./local.db uvicorn app.main:app --port 8080          # lalu ../scripts/smoke-test.sh
```

Dengan Docker (di EC2, memakai `~/ticket-service.env` bila ada): `./scripts/build-and-run.sh` dari root repo.

## Cleanup

Dilakukan setelah bukti pengujian dan rekaman video selesai (sudah dijalankan pada 10 Desember 2026; langkah 4 yang opsional tidak dilakukan, dan repo ECR dihapus lewat Console).

1. Hapus tiket uji: `curl -X DELETE http://localhost:8080/tickets/<id>` (atau lewat `/docs`).
2. Hentikan dan hapus container: `docker rm -f ticket-service`
3. Hapus kredensial dan konfigurasi: `rm ~/.aws/credentials ~/ticket-service.env`, lalu `docker logout <account>.dkr.ecr.us-east-1.amazonaws.com`
4. (Opsional) sebagai admin: `DROP DATABASE campus_ticketing;` dan `DROP USER 'ticket_app'@'%';`
5. Hapus image/repo ECR: `aws ecr delete-repository --repository-name ticket-service --force --region us-east-1`
6. Hapus rule 8080 dari security group (EC2 → Security → Edit inbound rules).
7. **End Lab** di halaman AWS Academy (jangan *Reset*).

`supplierdb` dan `MonolithicAppServer` milik lab, jadi **tidak dihapus**.

## Biaya

Memakai EC2 dan RDS bawaan lab (tanpa instance tambahan), sehingga biaya tambahan hanya penyimpanan ECR (< $0.10/bulan). Semua berjalan di kredit Learner Lab; lab di-**End** setiap selesai bekerja.

## Struktur repo

```
.
├── ticket-service/
│   ├── app/main.py          # FastAPI app (endpoint, validasi)
│   ├── app/db.py            # SQLAlchemy Core: MySQL/RDS (TLS) atau SQLite fallback
│   ├── Dockerfile           # python:3.12-slim, non-root, CA bundle RDS, HEALTHCHECK
│   ├── requirements.txt
│   └── tests/test_api.py    # unit test (15)
├── db/
│   ├── create-app-user.sql  # database + user ticket_app (REQUIRE SSL, least privilege)
│   └── schema.sql           # tabel tickets
├── notification-service/    # future work, tidak termasuk deployment final
├── scripts/
│   ├── lib.sh               # fungsi bersama
│   ├── build-and-run.sh     # build image + jalankan container
│   ├── smoke-test.sh        # uji CRUD, tampilkan kode HTTP
│   ├── push-to-ecr.sh       # login, tag, push ke ECR
│   ├── run-from-ecr.sh      # pull dari ECR dan jalankan
│   ├── test-persistence.sh  # uji persistensi data
│   ├── test-recovery.sh     # uji crash dan RDS tidak terjangkau
│   ├── check-after-reboot.sh# cek layanan setelah reboot EC2
│   └── test-security.sh     # uji keamanan dan validasi
├── .github/workflows/test.yml  # CI: unit test
├── .env.example             # contoh env file (tanpa rahasia)
└── docs/
    ├── architecture.png/.svg   # diagram as-built
    ├── DEPLOYMENT.md           # deployment lengkap langkah demi langkah
    ├── laporan-week12.pdf
    ├── bukti-aws/              # bukti Week 12 (B01-B11)
    └── bukti-final/            # bukti final (F01-F16)
```

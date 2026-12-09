# Deployment Final (v2) dan Bukti AWS (Track B)

Environment: **AWS Academy Learner Lab**, region **us-east-1**, LabVPC.
Target final: **EC2 + Docker + ECR + RDS MySQL**, data tersimpan di RDS dengan koneksi TLS terverifikasi, lengkap dengan pengujian persistensi, recovery, reboot, dan keamanan.

Ringkasan dan diagram ada di [`../README.md`](../README.md). Bukti final ada di `bukti-final/` (F01 sampai F16), bukti Week 12 di `bukti-aws/` (B01 sampai B11). Gambar yang belum ada di `bukti-final/` akan ditambahkan setelah pengujian dijalankan.

## Batasan lab (lab constraints)

| Percobaan | Hasil | Keputusan |
|---|---|---|
| `dynamodb:CreateTable`, Lambda | Ditolak kebijakan lab | Jalur serverless tidak mungkin → **Track B** (container) |
| AWS CloudShell | Ditolak ("Unable to create the environment… insufficient permissions") | Uji blokir IP lain dipindah ke EC2 yang memanggil IP publiknya sendiri (F13) |
| `ec2:RunInstances` (instance baru) | Ditolak | Memakai instance bawaan lab **MonolithicAppServer**; tanpa ALB/Auto Scaling |
| IAM instance profile | Tidak tersedia | Memakai **kredensial sesi sementara** hanya saat push ke ECR, lalu dihapus |
| Region lain (mis. ap-southeast-1) | Ditolak service control policy | Semua di **us-east-1** |
| Membuat database RDS sendiri | Tidak dipakai | Memakai RDS **`supplierdb`** yang disediakan lab; kami hanya membuat database dan user sendiri di dalamnya |

## Infrastruktur yang dipakai

| Resource | Nilai |
|---|---|
| EC2 | `MonolithicAppServer`, t2.micro, Ubuntu 20.04, LabVPC / Public Subnet1, IP privat 10.16.10.197, tanpa IAM instance role. IP publik bisa berubah setelah stop/start |
| Security group | SG lab: 22 dan 80 dari lab + **TCP 8080 hanya dari IP saya** |
| RDS | `supplierdb`, MySQL Community 8.4.11, db.t3.micro, us-east-1a (single-AZ), tidak publik (diverifikasi di F15c), endpoint `supplierdb.csp3bn4afy4i.us-east-1.rds.amazonaws.com:3306`. Database lab lain (`COFFEE`, `inventory`) tidak disentuh |
| Database kita | `campus_ticketing`, tabel `tickets`, user `ticket_app` (`SELECT, INSERT, UPDATE, DELETE` pada `campus_ticketing.*`, `REQUIRE SSL`) |
| Container | `ticket-service:v2`, host 8080 → container 8000, `--restart unless-stopped`, env file `~/ticket-service.env` (chmod 600, di luar repo) |
| ECR | Repo privat `ticket-service`, tag `v1` (Week 12), `v2`, `latest` |

> Port 80 di instance sudah dipakai aplikasi monolith Node.js bawaan lab, jadi `ticket-service` memakai 8080.

---

## Langkah deployment v2

### 1. Konsol AWS: EC2, RDS, dan security group
- EC2 → Instances → `MonolithicAppServer` (tab Details).

![Konsol EC2](bukti-final/F14_console-ec2.png)

- Tab Security → security group → **Edit inbound rules** → tambah *Custom TCP 8080, source My IP* (22 dan 80 sudah dari lab).
- RDS → Databases → `supplierdb`: pastikan engine MySQL 8.4.11, db.t3.micro, *Publicly accessible: No*, dan tab Connectivity menunjukkan endpoint serta `DBSecurityGroup` (lihat langkah pengetatan di bawah).

![Konsol RDS: daftar database](bukti-final/F15a_console-rds-list.png)

![Konsol RDS: connectivity](bukti-final/F15b_console-rds-connectivity.png)

Inbound rules SG EC2 (8080 hanya dari IP pemilik; 22 dan 80 bawaan lab, 22 dipertahankan karena EC2 Instance Connect di browser membutuhkannya, trade-off yang dicatat):

![Inbound SG EC2](bukti-final/F14b_sg-ec2-inbound.png)

**Cek RDS tidak publik.** Konsol: tab Connectivity menunjukkan *Internet access gateway: Disabled*.

![RDS konektivitas dan SG](bukti-final/F15c_rds-konektivitas-sg.png)

Dari luar AWS (laptop), endpoint harus me-resolve ke IP privat dan port 3306 tidak terjangkau:

```bash
dig +short supplierdb.csp3bn4afy4i.us-east-1.rds.amazonaws.com   # hasil: 10.16.30.155 (10.x, privat)
nc -vz -w 5 supplierdb.csp3bn4afy4i.us-east-1.rds.amazonaws.com 3306   # gagal/timeout dari internet
```

**Perketat `DBSecurityGroup`.** Aturan bawaan lab mengizinkan MySQL/Aurora 3306 dari `0.0.0.0/0` (RDS tidak publik, tetapi host mana pun di LabVPC bisa menjangkau database):

![DBSecurityGroup sebelum](bukti-final/F15d1_sg-rds-sebelum.png)

EC2 → Security Groups → `DBSecurityGroup` (sg-039f065d09dd56271) → Edit inbound rules: **hapus** aturan `0.0.0.0/0` lalu **tambah** MySQL/Aurora 3306 dengan source = SG EC2 `sg-0f3affef7888ed52d` (`Ec2AppNodeSecurityGroup`), deskripsi "MySQL hanya dari EC2 app". Konsol mewajibkan hapus + tambah karena aturan berbasis CIDR tidak bisa diubah menjadi referensi SG di tempat.

![DBSecurityGroup sesudah](bukti-final/F15d2_sg-rds-sesudah.png)

Verifikasi: karena SG bersifat stateful, koneksi lama tidak membuktikan apa pun; restart container agar membuat koneksi DB baru:

```bash
docker restart ticket-service && sleep 8 && curl -s localhost:8080/health
# status ok, database mysql, db_tls_cipher TLS_AES_256_GCM_SHA384, tickets 1
```

![Health setelah SG diperketat](bukti-final/F15d3_health-setelah-sg.png)

**Temuan: automated backup RDS Disabled.** Backup window Disabled, 0 snapshot (konfigurasi lab; tidak ada snapshot yang dibuat). Konsekuensi: tidak ada point-in-time recovery untuk database lab ini. Di akun nyata aktifkan automated backup (misalnya retensi 7 hari) dan Multi-AZ.

![RDS backup Disabled](bukti-final/F15e_rds-backup.png)

### 2. Pasang Docker dan klien MySQL (EC2 Instance Connect, user `ubuntu`)
```bash
sudo apt-get update -y && sudo apt-get install -y docker.io mysql-client
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu && newgrp docker
docker --version && docker ps
```

### 3. Setup database (sekali, sebagai admin, lewat TLS)
Unduh CA bundle RDS (publik, bukan rahasia). Edit `db/create-app-user.sql` di salinan lokal EC2: ganti `CHANGE_ME` dengan password `ticket_app` yang kuat (**jangan di-commit**).
```bash
git clone https://github.com/Jakiek/campus-ticketing.git && cd campus-ticketing
curl -sO https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
H=supplierdb.csp3bn4afy4i.us-east-1.rds.amazonaws.com

# uji koneksi TLS terverifikasi sebagai admin (F01)
mysql -h $H -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem -e "SHOW SESSION STATUS LIKE 'Ssl_cipher'; SELECT VERSION();"

# buat database + user, lalu tabel
mysql -h $H -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem < db/create-app-user.sql
mysql -h $H -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem < db/schema.sql
```
Cipher yang terpantau: `TLS_AES_256_GCM_SHA384`.

![Koneksi TLS EC2 ke RDS](bukti-final/F01_tls-ec2-ke-rds.png)

Verifikasi hak akses dan penolakan koneksi tanpa TLS:
```bash
mysql -h $H -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem -e "SHOW GRANTS FOR 'ticket_app'@'%';"
mysql -h $H -u ticket_app -p --ssl-mode=DISABLED -e "SELECT 1"      # harus ditolak: ERROR 1045
```

![SHOW GRANTS ticket_app](bukti-final/F02a_grants-ticket-app.png)

![Login tanpa TLS ditolak](bukti-final/F02b_tanpa-tls-ditolak.png)

### 4. Env file (di luar repo)
```bash
cp .env.example ~/ticket-service.env && chmod 600 ~/ticket-service.env
nano ~/ticket-service.env     # isi DB_PASSWORD milik ticket_app; DB_HOST sudah berisi endpoint supplierdb
```
Variabel penting: `DB_HOST`, `DB_PORT=3306`, `DB_NAME=campus_ticketing`, `DB_USER=ticket_app`, `DB_PASSWORD`, `DB_SSL_CA=/etc/ssl/rds/global-bundle.pem` (CA bundle sudah ada di image). Bila `DB_HOST` kosong, aplikasi jatuh ke SQLite (hanya untuk lokal).

### 5. Build dan jalankan v2
```bash
./scripts/build-and-run.sh        # build ticket-service:v2 dan jalankan dengan --env-file
curl -s localhost:8080/health     # database: mysql, db_tls_cipher: TLS_AES_256_GCM_SHA384
```

![Build dan run v2 terhubung ke RDS](bukti-final/F03_build-run-v2-rds.png)

### 6. Smoke test CRUD terhadap RDS
```bash
./scripts/smoke-test.sh           # harapan: 200, 201, 200, 200, 200, 204, 404
```

![Smoke test CRUD terhadap RDS](bukti-final/F04_smoke-test-crud-rds.png)

### 7. Push v2 ke ECR
Halaman lab → **AWS Details → AWS CLI: Show** → tempel blok `[default]` ke `~/.aws/credentials` di instance, lalu:
```bash
export AWS_DEFAULT_REGION=us-east-1
./scripts/push-to-ecr.sh v2       # juga menandai latest
```

![Push v2 ke ECR](bukti-final/F05_push-v2-ke-ecr.png)

![Konsol ECR: image v2](bukti-final/F06_ecr-console-v2.png)

### 8. Deploy ulang dari ECR, lalu hapus kredensial
```bash
./scripts/run-from-ecr.sh v2
docker logout <account>.dkr.ecr.us-east-1.amazonaws.com
rm ~/.aws/credentials
```

![Deploy ulang dari ECR](bukti-final/F07_redeploy-dari-ecr.png)

### 9. Akses publik
Dari browser laptop (IP yang diizinkan SG): `http://<ip-publik>:8080/docs` dan `http://<ip-publik>:8080/health`.

![Swagger UI via IP publik](bukti-final/F08_swagger-ip-publik.png)

### 10. Anggaran
**End Lab** setiap selesai bekerja; jangan memakai *Reset* (menghapus semua resource lab). Container memakai `--restart unless-stopped` dan data ada di RDS, sehingga keduanya bertahan saat instance di-stop/start. IP publik bisa berubah setelah restart.

---

## Pengujian

Semua pengujian di bawah sudah dijalankan dan lulus ; hasil lengkap ada di tabel di [`../README.md`](../README.md#pengujian). Jalankan dari EC2 di root repo, dengan container v2 berjalan.

### Persistensi data (F09)
```bash
./scripts/test-persistence.sh
```
Membuat tiket, mengubah status, menghapus container, membuat container baru dari image yang sama (tanpa volume), lalu membandingkan tiket. Harapan: tiket identik.

![Uji persistensi](bukti-final/F09_uji-persistensi.png)

### Recovery (F10)
```bash
./scripts/test-recovery.sh
```
- **(a) Crash proses:** `kill -9` pada proses aplikasi di host (bukan `docker kill`, karena Docker menganggapnya penghentian manual). Harapan: restart policy menjalankan ulang container dan `/health` kembali 200.
- **(b) RDS tidak terjangkau:** aturan iptables di chain `DOCKER-USER` menolak lalu lintas ke RDS:3306. Harapan: `/health` 503 `degraded` (container tetap hidup), lalu 200 setelah aturan dihapus, tanpa restart.
- **(c) Reboot** dilakukan manual (di bawah).

![Uji recovery](bukti-final/F10_uji-recovery.png)

### Reboot EC2 (F11a, F11b)
```bash
./scripts/check-after-reboot.sh   # sebelum: catat jumlah tiket
sudo reboot
# tunggu 1 sampai 2 menit, sambungkan lagi (IP publik bisa berubah)
./scripts/check-after-reboot.sh   # sesudah
```
Harapan: uptime kecil, container `ticket-service` naik sendiri, `/health` 200, data tetap ada.

![Sebelum reboot](bukti-final/F11a_sebelum-reboot.png)

![Setelah reboot](bukti-final/F11b_setelah-reboot.png)

### Keamanan (F12)
```bash
./scripts/test-security.sh
```
Memeriksa validasi input (4xx, bukan 5xx), SQL injection tersimpan sebagai teks, container non-root (uid 1001), TLS ke database aktif, dan tidak ada file rahasia di git.

![Uji keamanan](bukti-final/F12_uji-keamanan.png)

### Blokir IP lain (F13)
AWS CloudShell tidak bisa dipakai (ditolak lab, lihat tabel batasan). Sebagai gantinya, dari terminal EC2 sendiri panggil **IP publik EC2 itu sendiri**. Request keluar lewat Internet Gateway dan kembali dengan IP sumber = IP publik EC2, yang tidak ada di allow-list SG (8080 hanya dari IP saya):
```bash
echo "IP sumber: $(curl -s -m 5 https://checkip.amazonaws.com)"; curl -v --max-time 10 http://<ip-publik>:8080/health; echo "exit code: $?"
```
Harapan: `Connection timed out after 10001 milliseconds`, exit code 28. Hasil aktual: IP sumber `52.7.212.195`, timeout, exit code 28 (PASS). Pembanding: dari IP pemilik, `/health` dan `/docs` menjawab 200 (F08).

![SG memblokir IP lain](bukti-final/F13_sg-blokir-ip-lain.png)

### Unit test dan CI (F16)
```bash
cd ticket-service && python -m unittest discover -s tests -v    # 15 test
```
GitHub Actions (`.github/workflows/test.yml`) menjalankan perintah yang sama pada setiap push.

![GitHub Actions CI](bukti-final/F16_github-actions-ci.png)

---

## Cleanup
1. Hapus tiket uji (`curl -X DELETE http://localhost:8080/tickets/<id>`).
2. `docker rm -f ticket-service`
3. `rm ~/.aws/credentials ~/ticket-service.env` dan `docker logout <account>.dkr.ecr.us-east-1.amazonaws.com`
4. (Opsional) sebagai admin: `DROP DATABASE campus_ticketing;` dan `DROP USER 'ticket_app'@'%';`
5. `aws ecr delete-repository --repository-name ticket-service --force --region us-east-1`
6. Hapus rule 8080 dari security group.
7. **End Lab**.

`supplierdb` dan `MonolithicAppServer` milik lab dan tidak dihapus.

## Pengembangan lanjutan (future work)
- `notification-service` (email saat status berubah) tidak dibangun; lihat [`../notification-service/README.md`](../notification-service/README.md).
- RDS Multi-AZ, ALB + Auto Scaling, dan ECS tidak dapat dicoba di lab (instance baru diblokir).
- CI/CD otomatis ke ECR membutuhkan IAM role/kredensial jangka panjang yang tidak tersedia di lab.

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `permission denied ... docker.sock` | `newgrp docker`, atau sambungkan ulang Instance Connect |
| Laptop tidak bisa mengakses `:8080` | IP berubah. Edit rule 8080 → *My IP* |
| `Unable to locate credentials` / `ExpiredToken` saat push | Salin kredensial baru dari AWS Details (berganti tiap sesi lab) |
| Konsol logout sendiri | Klik **AWS** di halaman lab lagi; resource tetap ada |
| `/health` 503 `degraded` | RDS tidak terjangkau: cek `DB_HOST` di env file, security group RDS (3306 dari SG EC2 `sg-0f3affef7888ed52d`), dan `docker logs ticket-service`. Pastikan tidak ada aturan iptables sisa dari uji recovery (`sudo iptables -L DOCKER-USER -n`) |
| Container keluar saat start dengan "DB_SSL_CA file not found" atau "DB_PASSWORD is empty" | Periksa `~/ticket-service.env` dan pastikan dijalankan dengan `--env-file` |
| `ERROR 1045 Access denied` untuk `ticket_app` | Password salah, atau koneksi tanpa TLS (akun `REQUIRE SSL`); pakai `--ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem` |
| `kill -9` tidak memicu restart | Pastikan yang dimatikan PID proses di host (`docker inspect -f '{{.State.Pid}}'`), bukan `docker kill` |

---

## Week 12 (v1)

Versi awal (v1): SQLite di Docker volume `ticket-data`, image `ticket-service:v1` di ECR. Bukti dikumpulkan sebagai B01 sampai B11.

| # | Bukti |
|---|---|
| B01 | [Sesi lab AWS Academy aktif (us-east-1)](bukti-aws/B01_sesi-lab-aktif.png) |
| B02 | [Repositori ECR privat ticket-service](bukti-aws/B02_repositori-ecr.png) |
| B03 | [Instance EC2 MonolithicAppServer](bukti-aws/B03_detail-instance-ec2.png) |
| B04 | [Inbound rules security group (8080 dari IP saya)](bukti-aws/B04_inbound-security-group.png) |
| B05 | [Docker build dan container berjalan](bukti-aws/B05_build-dan-run-container.png) |
| B06 | [Smoke test CRUD (200, 201, 200, 200, 200, 204, 404)](bukti-aws/B06_uji-crud-smoke-test.png) |
| B07 | [Swagger UI via IP publik](bukti-aws/B07_swagger-ui-ip-publik.png) |
| B08 | [GET /tickets via IP publik](bukti-aws/B08_daftar-tiket-ip-publik.png) |
| B09 | [Push image ke ECR (v1, latest)](bukti-aws/B09_push-image-ke-ecr.png) |
| B10 | [Konsol ECR: image latest, v1](bukti-aws/B10_image-di-konsol-ecr.png) |
| B11 | [Redeploy dari image ECR](bukti-aws/B11_redeploy-dari-ecr.png) |

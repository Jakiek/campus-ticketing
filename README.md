# Campus Facility Ticketing on AWS (Track B: Containers)

Proyek individu Cloud Computing, **Week 12: Design & AWS Setup**.
**Track B: Amazon EC2 + Docker + Amazon ECR** di **AWS Academy Lab Project** (us-east-1).

Mahasiswa dan staf melaporkan kerusakan fasilitas kampus (AC, listrik, jaringan, proyektor, furnitur) sebagai **tiket**. Teknisi memperbarui status tiket sampai selesai. Selama ini laporan masuk lewat chat atau lisan, sehingga mudah hilang dan tidak bisa dilacak.

![Architecture](docs/architecture.png)

## Services

| Service | Status Week 12 | Fungsi | Port |
|---|---|---|---|
| `ticket-service` | ✅ **Dibangun** (Docker image, di ECR) | CRUD tiket, REST API + Swagger UI | 8080 (host) → 8000 (container) |
| `notification-service` | 🗓️ Direncanakan | Notifikasi email saat status tiket berubah (Amazon SNS) | 8081 (internal) |

## Arsitektur

| Komponen | Layanan / tools | Konfigurasi |
|---|---|---|
| Compute | Amazon EC2 | `MonolithicAppServer` (instance bawaan lab), t2.micro, Ubuntu 20.04, Docker 26 |
| Container | Docker | `ticket-service` (Python 3.12, FastAPI, uvicorn), non-root user, healthcheck |
| Registry | Amazon ECR (private) | repo `ticket-service`, tag `v1` + `latest`, AES-256 |
| Storage | SQLite di Docker volume `ticket-data` | data tetap ada walaupun container diganti |
| Network | LabVPC, Public Subnet1, security group lab | ditambah rule TCP 8080 hanya dari IP saya (22 dan 80 sudah ada dari lab) |
| IAM | Kredensial sesi sementara AWS Academy | hanya dipasang saat push/pull ECR, lalu dihapus (`rm ~/.aws/credentials`, `docker logout`) |

## Data entity: `Ticket`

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

## CRUD endpoints (`ticket-service`)

| Operasi | Method & path | Sukses | Error |
|---|---|---|---|
| **Create** | `POST /tickets` | 201 + tiket baru | 422 validasi |
| **Read** | `GET /tickets` (filter `?status=&category=`) · `GET /tickets/{id}` | 200 | 404 |
| **Update** | `PUT /tickets/{id}`, mis. `{"status":"IN_PROGRESS","assignee":"Pak Budi"}` | 200 + tiket terbaru | 400 kosong · 404 · 422 |
| **Delete** | `DELETE /tickets/{id}` | 204 | 404 |

Tambahan: `GET /health` (status + jumlah tiket) dan `GET /docs` (Swagger UI).

## Struktur repo

```
.
├── ticket-service/
│   ├── app/main.py          # FastAPI app + SQLite
│   ├── Dockerfile           # python:3.12-slim (ECR Public), non-root, HEALTHCHECK
│   ├── requirements.txt
│   └── tests/test_api.py    # unit test lokal
├── notification-service/    # service kedua (direncanakan)
├── scripts/
│   ├── build-and-run.sh     # build image + jalankan container di EC2
│   ├── smoke-test.sh        # uji semua endpoint CRUD, tampilkan kode HTTP
│   ├── push-to-ecr.sh       # login, tag, push ke ECR
│   └── run-from-ecr.sh      # hapus image lokal, pull dari ECR, jalankan
└── docs/
    ├── architecture.png/.svg
    ├── laporan-week12.pdf
    ├── DEPLOYMENT.md        # deployment plan langkah demi langkah + daftar screenshot
    └── bukti-aws/           # screenshot bukti AWS
```

## Bukti AWS (Week 12)

| # | Bukti |
|---|---|
| B01 | [AWS Academy lab session active (us-east-1)](docs/bukti-aws/B01_sesi-lab-aktif.png) |
| B02 | [ECR private repository ticket-service](docs/bukti-aws/B02_repositori-ecr.png) |
| B03 | [EC2 instance MonolithicAppServer](docs/bukti-aws/B03_detail-instance-ec2.png) |
| B04 | [Security group inbound rules (8080 from my IP)](docs/bukti-aws/B04_inbound-security-group.png) |
| B05 | [Docker build and container running](docs/bukti-aws/B05_build-dan-run-container.png) |
| B06 | [CRUD smoke test (200, 201, 200, 200, 200, 204, 404)](docs/bukti-aws/B06_uji-crud-smoke-test.png) |
| B07 | [Swagger UI via public IP](docs/bukti-aws/B07_swagger-ui-ip-publik.png) |
| B08 | [GET /tickets via public IP](docs/bukti-aws/B08_daftar-tiket-ip-publik.png) |
| B09 | [Image pushed to ECR (v1, latest)](docs/bukti-aws/B09_push-image-ke-ecr.png) |
| B10 | [ECR console: image latest, v1](docs/bukti-aws/B10_image-di-konsol-ecr.png) |
| B11 | [Container redeployed from the ECR image](docs/bukti-aws/B11_redeploy-dari-ecr.png) |

Langkah lengkap beserta screenshot: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## Menjalankan lokal

```bash
cd ticket-service
pip install -r requirements.txt httpx
python -m unittest discover -s tests -v                       # 5 test
DB_PATH=./local.db uvicorn app.main:app --port 8080          # lalu ../scripts/smoke-test.sh
```
Dengan Docker: `./scripts/build-and-run.sh` dari root repo.

## Deployment plan

Lengkap di [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Ringkasnya:

1. **Week 12 (sekarang):** ECR repo → buka port 8080 di security group → pasang Docker di MonolithicAppServer → `git clone` → `build-and-run.sh` → `smoke-test.sh` → `push-to-ecr.sh` → `run-from-ecr.sh`.
2. **Week 13:** bangun `notification-service`; jalankan kedua container dengan Docker Compose di jaringan internal.
3. **Week 14:** pindah ke **Amazon ECS** (pull image dari ECR) di belakang Application Load Balancer; data ke Amazon RDS.
4. **CI/CD:** GitHub Actions build & push image ke ECR pada setiap push ke `main`.

## Biaya & budget

Memakai instance bawaan lab (tanpa instance tambahan); ECR < $0.10/bulan. Lab di-**End** setiap selesai bekerja.

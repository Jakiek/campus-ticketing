# Deployment Plan & Panduan Bukti AWS (Track B, Learner Lab)

Target Week 12: **EC2 + Docker + ECR** berjalan dan konektivitas CRUD terverifikasi.
Estimasi waktu: **±45–60 menit**. Estimasi biaya: t3.micro ±$0.0104/jam, jadi beberapa jam pengujian **< $0.10**. ECR < 1 GB ≈ $0.10/bulan.

> Semua langkah di region **us-east-1 (N. Virginia)**. Region lain diblokir oleh service control policy Learner Lab.
> Simpan screenshot ke `docs/evidence/` dengan nama di kolom 📸.

---

## 0. Start Learner Lab
Start Lab, tunggu indikator hijau, klik **AWS**, lalu pastikan region **N. Virginia**.
📸 `01-learner-lab.png`: Learner Lab aktif + sisa budget.

## 1. Amazon ECR: repository
ECR → **Create repository** → Private → name `ticket-service` → Create.
📸 `02-ecr-repository.png`: repository `ticket-service` (URI terlihat).

## 2. Amazon EC2: launch instance
EC2 → **Launch instance**:

| Setting | Nilai |
|---|---|
| Name | `ticketing-server` |
| AMI | Amazon Linux 2023 |
| Instance type | `t3.micro` |
| Key pair | `vockey` (atau *Proceed without key pair*, karena koneksi lewat Instance Connect) |
| Security group (baru) `ticketing-sg` | SSH 22 dari `18.206.107.24/29` (EC2 Instance Connect us-east-1) · Custom TCP **8080** dari **My IP** |
| IAM instance profile | `LabInstanceProfile` |
| User data | lihat di bawah |

```bash
#!/bin/bash
dnf install -y docker git
systemctl enable --now docker
usermod -aG docker ec2-user
```
Launch, lalu tunggu **Instance state = Running** dan **Status checks = 2/2 passed**.
📸 `03-ec2-instance.png`: detail instance (ID, t3.micro, VPC/subnet, public IP, IAM role).
📸 `04-security-group.png`: inbound rules `ticketing-sg`.

## 3. Push repo ke GitHub (dari laptop)
Buat repo **public** baru di GitHub bernama `campus-ticketing` (kosong, tanpa README), lalu jalankan:
```bash
cd campus-ticketing
git remote add origin https://github.com/<username>/campus-ticketing.git
git push -u origin main
```

## 4. Connect ke EC2 & build container
EC2 → pilih instance → **Connect** → tab **EC2 Instance Connect** → **Connect**. Di terminal browser:
```bash
docker --version && git --version          # cek user data sudah jalan
git clone https://github.com/<username>/campus-ticketing.git
cd campus-ticketing
./scripts/build-and-run.sh
```
> Jika muncul `permission denied ... docker.sock`, jalankan `newgrp docker` lalu ulangi.
> Jika `docker: command not found`, jalankan isi user data secara manual dengan `sudo`.

📸 `05-docker-build-run.png`: output `build-and-run.sh` (health OK + `docker ps` status *Up (healthy)*).

## 5. Uji konektivitas CRUD
Di EC2:
```bash
./scripts/smoke-test.sh
```
Dari **laptop** (bukti akses lewat internet → security group → container):
```bash
./scripts/smoke-test.sh http://<PUBLIC-IP>:8080
```
Lalu buka di browser `http://<PUBLIC-IP>:8080/docs` (Swagger UI) dan `http://<PUBLIC-IP>:8080/tickets`.
📸 `06-crud-smoke-test.png`: urutan kode HTTP 200, 201, 200, 200, 200, 204, 404.
📸 `07-swagger-docs.png`: Swagger UI dari public IP.

Buat 1–2 tiket yang dibiarkan tersimpan (bisa lewat Swagger **POST /tickets → Try it out**), lalu
📸 `08-tickets-list.png`: `GET /tickets` di browser menampilkan data.

## 6. Push image ke Amazon ECR
```bash
./scripts/push-to-ecr.sh
```
Kredensial berasal dari **LabInstanceProfile** (instance role), jadi tidak ada access key.
📸 `09-ecr-push.png`: output push + tabel `describe-images`.
📸 `10-ecr-image-v1.png`: Console ECR → `ticket-service` → image tag `v1` dan `latest`.

## 7. Jalankan ulang dari image ECR
```bash
./scripts/run-from-ecr.sh
./scripts/smoke-test.sh
```
📸 `11-run-from-ecr.png`: `docker pull` dari ECR + container jalan + health OK (data tiket tetap ada karena volume `ticket-data`).

## 8. Hemat budget
- EC2 → instance → **Instance state → Stop** (bukan Terminate, supaya bisa dipakai minggu depan).
- **End Lab**.

---

## Troubleshooting

| Gejala | Solusi |
|---|---|
| Instance Connect gagal / timeout | Cek SG: SSH 22 dari `18.206.107.24/29`. Jika masih gagal, ubah sementara ke **My IP**, atau pakai **Session Manager** (tab Connect). |
| Laptop tidak bisa akses `:8080` | Rule 8080 harus dari **My IP** yang sekarang (IP berubah kalau ganti Wi-Fi). Edit rule → *My IP*. |
| `Unable to locate credentials` / `AccessDenied` saat push ECR | Instance profile belum terpasang: EC2 → Actions → Security → **Modify IAM role** → `LabInstanceProfile`. Jika tidak diizinkan: Learner Lab → **AWS Details → AWS CLI: Show**, paste ke `~/.aws/credentials` di EC2, push, lalu **hapus file itu** (`rm ~/.aws/credentials`). |
| Launch instance ditolak | Pakai instance yang sudah ada di lab (EC2 → Instances), atau t2.micro. Langkah 4–7 tetap sama. |
| `docker build` gagal tarik base image | Coba ulang. Alternatif: ganti baris `FROM` menjadi `python:3.12-slim` (Docker Hub). |

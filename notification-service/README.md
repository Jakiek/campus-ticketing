# notification-service (future work, tidak termasuk deployment final)

**Status: tidak dibangun.** Service ini hanya rancangan dan tidak ada di deployment final maupun di diagram arsitektur as-built. Folder ini dipertahankan sebagai dokumentasi rencana pengembangan lanjutan.

**Mengapa tidak dibangun**
- Keterbatasan lingkup dan waktu proyek: prioritas diberikan pada migrasi penyimpanan ke Amazon RDS MySQL, keamanan (TLS, least privilege), dan pengujian ketahanan (persistensi, recovery, reboot).
- Amazon SNS (atau SES) kemungkinan besar diblokir oleh kebijakan AWS Academy Learner Lab (seperti DynamoDB, Lambda, dan `ec2:RunInstances`), sehingga fitur email tidak dapat diverifikasi end-to-end. Hal ini belum diuji secara langsung.

**Rancangan (jika dikerjakan nanti)**

*Tujuan:* memberi tahu pelapor saat status tiket berubah (OPEN → IN_PROGRESS → RESOLVED), dan mengirim ringkasan harian tiket HIGH yang masih terbuka ke teknisi.

- Image Docker `notification-service` sendiri, di repositori ECR sendiri.
- `ticket-service` memanggil `POST /notify` pada service ini (jaringan Docker internal) setiap kali `status` berubah; service mengirim email lewat Amazon SNS (atau SES bila tersedia).
- Endpoint: `POST /notify`, `GET /health`.
- Berjalan di host EC2 yang sama (port 8081, hanya internal).

# Deployment Plan & AWS Evidence (Track B)

Environment: **AWS Academy Lab Project** (account sandbox, region **us-east-1**).
Target Week 12: **EC2 + Docker + ECR** running, CRUD connectivity verified from the internet.

## Lab constraints found during setup

| Attempt | Result | Decision |
|---|---|---|
| `dynamodb:CreateTable`, Lambda | Denied by lab policy | Serverless track not possible → **Track B** |
| `ec2:RunInstances` (new instance) | Denied | Reuse the lab-provided instance **MonolithicAppServer** |
| IAM instance profile | None available | Use **temporary session credentials** only during the ECR push, then delete them |
| Other regions (e.g. ap-southeast-1) | Denied by service control policy | Everything in **us-east-1** |

## Infrastructure used

| Resource | Value |
|---|---|
| EC2 instance | `MonolithicAppServer` (i-07a41e78d4bdeae16), t2.micro, Ubuntu 20.04, LabVPC / Public Subnet1, public IP 34.227.172.60 |
| Security group | Lab SG `Ec2AppNodeSecurityGroup`: existing 22 and 80 + **added TCP 8080 from my IP only** |
| Container | `ticket-service:v1`, host port 8080 → container 8000, volume `ticket-data` |
| ECR | private repo `ticket-service`, tags `v1` and `latest`, AES-256 |

> Port 80 on the instance is already used by the lab's monolithic Node.js app, so ticket-service uses 8080.

---

## Steps

![AWS Academy lab session active (us-east-1)](bukti-aws/B01_sesi-lab-aktif.png)

### 1. ECR repository (Console)
ECR → Create repository → Private → `ticket-service` → Mutable, AES-256 → Create.

![ECR private repository ticket-service](bukti-aws/B02_repositori-ecr.png)

### 2. EC2 instance and network
- EC2 → Instances → `MonolithicAppServer` (Details tab).

![EC2 instance MonolithicAppServer](bukti-aws/B03_detail-instance-ec2.png)

- Security tab → security group → **Edit inbound rules** → add *Custom TCP 8080, source My IP*.

![Security group inbound rules (8080 from my IP)](bukti-aws/B04_inbound-security-group.png)

### 3. Install Docker (EC2 Instance Connect, user `ubuntu`)
```bash
sudo apt-get update -y && sudo apt-get install -y docker.io
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu && newgrp docker
docker --version && docker ps
```

### 4. Clone, build and run
```bash
git clone https://github.com/<username>/campus-ticketing.git
cd campus-ticketing
./scripts/build-and-run.sh
```

![Docker build and container running](bukti-aws/B05_build-dan-run-container.png)

### 5. CRUD connectivity test
```bash
./scripts/smoke-test.sh              # expect 200, 201, 200, 200, 200, 204, 404
```
From a laptop browser: `http://<public-ip>:8080/docs` and `http://<public-ip>:8080/tickets`.

![CRUD smoke test (200, 201, 200, 200, 200, 204, 404)](bukti-aws/B06_uji-crud-smoke-test.png)

![Swagger UI via public IP](bukti-aws/B07_swagger-ui-ip-publik.png)

![GET /tickets via public IP](bukti-aws/B08_daftar-tiket-ip-publik.png)

### 6. Push the image to Amazon ECR
Lab page → **AWS Details → AWS CLI: Show** → paste the `[default]` block into `~/.aws/credentials` on the instance, then:
```bash
export AWS_DEFAULT_REGION=us-east-1
./scripts/push-to-ecr.sh
```

![Image pushed to ECR (v1, latest)](bukti-aws/B09_push-image-ke-ecr.png)

![ECR console: image latest, v1](bukti-aws/B10_image-di-konsol-ecr.png)

### 7. Redeploy from ECR, then remove credentials
```bash
./scripts/run-from-ecr.sh
docker logout <account>.dkr.ecr.us-east-1.amazonaws.com
rm ~/.aws/credentials
```

![Container redeployed from the ECR image](bukti-aws/B11_redeploy-dari-ecr.png)

### 8. Budget
**End Lab** after each session. Do **not** use *Reset* (it deletes all lab resources).
The container uses `--restart unless-stopped` and the data lives in a Docker volume, so both survive an instance stop/start. The public IP may change after restart.

---

## Next phases
1. **Week 13:** build `notification-service`; run both containers with Docker Compose on an internal network.
2. **Week 14:** run images from ECR on Amazon ECS behind a load balancer (if the lab allows), data in Amazon RDS.
3. **CI/CD:** GitHub Actions builds and pushes the image to ECR on every push to `main`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `permission denied ... docker.sock` | `newgrp docker`, or reconnect Instance Connect |
| Laptop cannot reach `:8080` | Your IP changed. Edit the 8080 rule → *My IP* |
| `Unable to locate credentials` / `ExpiredToken` on push | Copy fresh credentials from AWS Details (they change every lab session) |
| Console signed out | Click **AWS** on the lab page again; resources are kept |

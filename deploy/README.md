# HybriDFS Deployment Guide

## Arsitektur Deployment

```
┌─────────────────────────────────────────────────────────────┐
│                      INTERNET                                │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                    VPS (Master Node)                         │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  Tailscale IP: 100.x.x.x                            │    │
│  │  Flask + Gunicorn (port 5000)                       │    │
│  │  SQLite Database                                     │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
                            │
                    Tailscale VPN
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│  Local PC 1   │   │  Local PC 2   │   │  Local PC N   │
│  (Worker 1)   │   │  (Worker 2)   │   │  (Worker N)   │
│  Docker       │   │  Docker       │   │  Docker       │
│  100.x.x.y    │   │  100.x.x.z    │   │  100.x.x.w    │
└───────────────┘   └───────────────┘   └───────────────┘
```

## Task 15.1: Deploy Master Node ke VPS

### 1. Setup VPS (Ubuntu 22.04)

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER

# Install Tailscale
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

### 2. Clone Repository

```bash
git clone <your-repo-url> hybridfs
cd hybridfs
```

### 3. Build dan Run Master Node

```bash
# Build image
docker build -f docker/Dockerfile.master -t hybridfs-master .

# Run container
docker run -d \
  --name hybridfs-master \
  -p 5000:5000 \
  -v hybridfs_data:/app/data \
  --restart unless-stopped \
  hybridfs-master
```

### 4. Verifikasi

```bash
# Cek container running
docker ps

# Cek logs
docker logs hybridfs-master

# Test endpoint
curl http://localhost:5000/api/nodes

# Catat Tailscale IP
tailscale ip -4
# Contoh output: 100.64.0.1
```

## Task 15.2: Configure Worker Nodes di Local PC

### 1. Install Tailscale di Local PC

**Windows:**
- Download dari https://tailscale.com/download/windows
- Install dan login dengan akun yang sama dengan VPS

**Linux:**
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

### 2. Verifikasi Koneksi ke VPS

```bash
# Ping VPS via Tailscale
ping 100.64.0.1  # Ganti dengan Tailscale IP VPS

# Test Master Node
curl http://100.64.0.1:5000/api/nodes
```

### 3. Run Worker Container

```bash
# Set MASTER_URL ke Tailscale IP VPS
MASTER_URL=http://100.64.0.1:5000 docker-compose up -d worker1
```

Atau edit `.env` file:
```env
MASTER_URL=http://100.64.0.1:5000
```

### 4. Verifikasi Worker Terdaftar

```bash
# Dari VPS atau local
curl http://100.64.0.1:5000/api/nodes
# Harus muncul worker dengan status ONLINE
```

## Task 15.3: Run Throughput Benchmark

### 1. Buat Test File 500MB

```bash
# Linux/Mac
dd if=/dev/urandom of=testfile_500mb.bin bs=1M count=500

# Windows PowerShell
$bytes = New-Object byte[] (500MB)
(New-Object Random).NextBytes($bytes)
[IO.File]::WriteAllBytes("testfile_500mb.bin", $bytes)
```

### 2. Upload via Worker Node (High Throughput)

```bash
# Request upload token dari Master
curl -X POST http://100.64.0.1:5000/api/request_upload \
  -H "Content-Type: application/json" \
  -d '{"filename": "testfile_500mb.bin", "size_mb": 500}'

# Response akan berisi upload_token dan target worker
# Upload ke worker dengan token
time curl -X POST http://<worker_ip>:6001/api/store_file \
  -H "X-Upload-Token: <token>" \
  -F "file=@testfile_500mb.bin"
```

### 3. Upload Langsung ke VPS (Comparison)

```bash
# Untuk comparison, upload file kecil langsung ke VPS
# (VPS biasanya punya bandwidth terbatas)
```

### 4. Cek Benchmark Results

```bash
# Di VPS
docker exec hybridfs-master cat /app/data/benchmark_log.csv
```

## Environment Variables

| Variable | Default | Deskripsi |
|----------|---------|-----------|
| `MASTER_URL` | `http://localhost:5000` | URL Master Node (Tailscale IP) |
| `WORKER_NODE_ID` | `worker-1` | ID unik worker |
| `WORKER_PORT` | `6001` | Port worker |
| `DATABASE_PATH` | `hybridfs.db` | Path SQLite database |
| `BENCHMARK_LOG_PATH` | `benchmark_log.csv` | Path benchmark log |

## Troubleshooting

### Worker tidak bisa connect ke Master
1. Pastikan Tailscale running di kedua mesin
2. Cek `tailscale status` untuk melihat peers
3. Test ping antar Tailscale IP
4. Pastikan port 5000 tidak di-block firewall VPS

### Tailscale tidak bisa connect
```bash
# Restart Tailscale
sudo tailscale down
sudo tailscale up

# Cek status
tailscale status
```

### Docker permission denied
```bash
sudo usermod -aG docker $USER
# Logout dan login kembali
```

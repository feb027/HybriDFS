# HybriDFS Docker Setup

## Quick Start

### 1. Jalankan Master Node (di host)
```bash
# Di terminal pertama
python -m flask run --port 5000
```

### 2. Jalankan Worker Nodes (Docker)
```bash
# Di terminal kedua
docker-compose up -d
```

### 3. Cek Status
```bash
# Lihat container yang berjalan
docker-compose ps

# Lihat logs
docker-compose logs -f

# Cek dashboard
# Buka http://localhost:5000/dashboard
```

## Konfigurasi

### Environment Variables

| Variable | Default | Deskripsi |
|----------|---------|-----------|
| `MASTER_URL` | `http://host.docker.internal:5000` | URL Master Node |
| `WORKER_NODE_ID` | `worker-1` | ID unik worker |
| `WORKER_PORT` | `6001` | Port worker |
| `STORAGE_PATH` | `/app/storage` | Path penyimpanan file |

### Custom Master URL
```bash
# Jika Master Node di IP lain
MASTER_URL=http://192.168.1.100:5000 docker-compose up -d
```

## Commands

```bash
# Build ulang images
docker-compose build

# Start workers
docker-compose up -d

# Stop workers
docker-compose down

# Lihat logs worker1
docker-compose logs worker1

# Restart worker tertentu
docker-compose restart worker1

# Scale workers (tambah worker3, worker4, dst)
# Edit docker-compose.yml untuk menambah service baru
```

## Testing Multi-Container Setup

### Test 14.1: Scalability dengan 2 Workers
```bash
# 1. Start Master Node (terminal 1)
python -m flask run --port 5000

# 2. Start Workers (terminal 2)
docker-compose up -d

# 3. Verifikasi workers terdaftar
curl http://localhost:5000/api/nodes

# Atau buka dashboard: http://localhost:5000/dashboard
# Harus ada 2 nodes dengan status ONLINE
```

### Test 14.2: Fault Tolerance
```bash
# 1. Stop worker1
docker-compose stop worker1

# 2. Tunggu 60 detik, lalu cek dashboard
# worker1 harus berubah jadi OFFLINE

# 3. Start ulang worker1
docker-compose start worker1

# 4. Cek dashboard - worker1 harus kembali ONLINE
```

### Automated Testing Script
```bash
python scripts/test_docker_compose.py
```

## Troubleshooting

### Worker tidak bisa connect ke Master
1. Pastikan Master Node sudah running di port 5000
2. Cek firewall tidak memblokir koneksi
3. Untuk Linux, gunakan `--add-host=host.docker.internal:host-gateway`

### Storage penuh
```bash
# Cek disk usage
docker system df

# Hapus unused volumes
docker volume prune
```

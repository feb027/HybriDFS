# HybriDFS

**High-Performance Distributed File Storage with Hybrid Cloud-Edge Architecture**

> Tugas Besar UAS - Komputasi Paralel dan Terdistribusi  
> **Kelompok 5A**

## 👥 Anggota Kelompok

| No | Nama | NIM |
|----|------|-----|
| 1 | Desti Karmini Nudhatilah | 237006001 |
| 2 | Renasya Malkahaq | 237006007 |
| 3 | Rovi Fauzan | 237006022 |
| 4 | Febnawan Fatur Rochman | 237006029 |

---

## 📖 Deskripsi

HybriDFS adalah sistem file terdistribusi (Distributed File System) yang mengimplementasikan **Hybrid Cloud-Edge Architecture**. Sistem ini memanfaatkan:

- **VPS (Master Node)**: Server cloud dengan spesifikasi standar untuk manajemen metadata dan koordinasi
- **Local PC (Worker Node)**: Komputer lokal berperforma tinggi untuk menyimpan file besar

Dengan arsitektur ini, sistem dapat mengoptimalkan **throughput** dan **biaya** penyimpanan dengan melakukan **Smart Routing** berdasarkan ukuran file.

---

## 🏗️ Arsitektur Sistem

### Diagram Arsitektur

```mermaid
flowchart TB
    subgraph Client["👤 Client (Browser)"]
        Dashboard["Web Dashboard"]
    end
    
    subgraph VPS["☁️ VPS - Master Node"]
        API["Flask API Server\n:5000"]
        Router["Smart Router"]
        Registry["Node Registry"]
        TokenMgr["Token Manager"]
        DB[(SQLite\nMetadata DB)]
        Benchmark["Benchmark Logger"]
    end
    
    subgraph Network["🔒 Tailscale VPN Network"]
        TS["Encrypted P2P Connection"]
    end
    
    subgraph Workers["💻 Worker Nodes (Local PCs)"]
        W1["Worker 1\nfebnawan-pc\n:6001"]
        W2["Worker 2\nanggota2-pc\n:6001"]
        W3["Worker 3\nanggota3-pc\n:6001"]
        W4["Worker 4\nanggota4-pc\n:6001"]
    end
    
    Dashboard <--> API
    API --> Router
    Router --> Registry
    Router --> TokenMgr
    API --> DB
    API --> Benchmark
    
    Registry <-.->|Heartbeat| TS
    TS <-.-> W1
    TS <-.-> W2
    TS <-.-> W3
    TS <-.-> W4
    
    Dashboard -->|"File > 10MB\n(Direct Transfer)"| TS
```

### Sequence Diagram - Upload File

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (Browser)
    participant M as Master Node (VPS)
    participant W as Worker Node (Local PC)
    
    Note over W,M: Worker Registration (Startup)
    W->>M: POST /api/heartbeat
    M-->>W: 201 OK (Registered)
    
    loop Every 10 seconds
        W->>M: POST /api/heartbeat
        M-->>W: 200 OK
    end
    
    Note over C,M: User Upload File (> 10MB)
    C->>M: POST /api/request_upload {filename, size_mb}
    M->>M: Smart Router: Check size > 10MB
    M->>M: Select best Worker (most free space)
    M->>M: Generate upload token
    M-->>C: {action: "direct_transfer", target_ip, token}
    
    C->>W: POST /api/store_file + File + Token
    W->>M: POST /api/validate_token
    M-->>W: 200 OK (Valid)
    W->>W: Save file to storage
    W->>M: POST /api/upload_confirm
    M->>M: Save metadata to DB
    M->>M: Log to benchmark_log.csv
    W-->>C: 201 OK {file_id, upload_time}
```

### Sequence Diagram - Fault Tolerance

```mermaid
sequenceDiagram
    participant M as Master Node
    participant W as Worker Node
    participant S as Health Scheduler
    
    Note over M,W: Normal Operation
    W->>M: Heartbeat (every 10s)
    M->>M: Update last_heartbeat timestamp
    
    Note over W: Worker Crashes/Disconnects
    W-xM: No heartbeat
    
    loop Every 10 seconds
        S->>M: Check stale nodes
        M->>M: Compare timestamps
        Note over M: If last_heartbeat > 15s ago
        M->>M: Set status = OFFLINE
    end
    
    Note over M: Dashboard shows OFFLINE (red)
    
    Note over W: Worker Recovers
    W->>M: Heartbeat
    M->>M: Set status = ONLINE
    Note over M: Dashboard shows ONLINE (green)
```

### Smart Routing Logic

```mermaid
flowchart TD
    A[Client Request Upload] --> B{File Size > 10MB?}
    B -->|Yes| C[Select Worker Node]
    B -->|No| D[Upload to Master Local]
    
    C --> E{Any Worker Online?}
    E -->|Yes| F[Pick Worker with Most Free Space]
    E -->|No| G[Return Error: No Workers]
    
    F --> H[Generate Upload Token]
    H --> I[Return: direct_transfer + Worker IP]
    
    D --> J[Generate Upload Token]
    J --> K[Return: local_upload]
    
    I --> L[Client uploads directly to Worker]
    K --> M[Client uploads to Master]
```

---

## ✨ Fitur Utama

| Fitur | Deskripsi |
|-------|-----------|
| **Smart Routing** | File >10MB otomatis diarahkan ke Worker Node untuk throughput tinggi |
| **Multi-Worker Support** | Mendukung banyak Worker Node, otomatis load balancing |
| **Fault Tolerance** | Deteksi node offline dalam 15 detik |
| **Secure Upload** | Token-based authorization untuk setiap upload |
| **Web Dashboard** | Monitoring real-time nodes dan files |
| **Benchmark Logging** | Pencatatan throughput ke CSV |
| **Tailscale VPN** | Koneksi aman antar node via encrypted tunnel |

---

## 🛠️ Tech Stack

- **Backend**: Python 3.9+, Flask
- **Database**: SQLite
- **Network**: Tailscale VPN
- **Container**: Docker, Docker Compose
- **Testing**: Pytest, Hypothesis (Property-based testing)

---

## 📁 Struktur Project

```
HybriDFS/
├── master/                     # Master Node (VPS)
│   ├── app.py                 # Flask API server
│   ├── router.py              # Smart routing logic
│   ├── registry.py            # Worker node registry
│   ├── token_manager.py       # Upload token management
│   ├── benchmark.py           # Performance logging
│   ├── scheduler.py           # Background health check
│   ├── database.py            # SQLite operations
│   ├── models.py              # Data models
│   └── templates/
│       └── dashboard.html     # Web dashboard UI
│
├── worker/                     # Worker Node (Local PC)
│   ├── app.py                 # Flask API server
│   ├── heartbeat.py           # Heartbeat service
│   ├── storage.py             # File storage management
│   └── __main__.py            # Entry point
│
├── tests/                      # Test suite
│   ├── property/              # Property-based tests
│   └── integration/           # Integration tests
│
├── docker/
│   └── Dockerfile.worker      # Docker image for worker
│
├── config.py                   # Configuration settings
├── docker-compose.yml          # Multi-worker setup
├── requirements.txt            # Python dependencies
└── benchmark_log.csv           # Upload performance log
```

---

## 🚀 Cara Menjalankan

### Prerequisites

- Python 3.9+
- Tailscale account
- Docker (optional, untuk menjalankan worker di container)

### 1. Setup Tailscale Network

#### Di VPS (Master Node):
```bash
# Install Tailscale
curl -fsSL https://tailscale.com/install.sh | sh

# Aktifkan dan login
sudo tailscale up
# Buka URL yang muncul di browser untuk login
```

#### Di Local PC (Worker Node):
```bash
# Windows: Download dari https://tailscale.com/download/windows
# Linux:
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up

# Atau pakai auth key (lebih cepat):
sudo tailscale up --authkey=tskey-auth-xxxxx
```

#### Dapatkan Auth Key (untuk invite anggota):
1. Buka https://login.tailscale.com/admin/settings/keys
2. Klik "Generate auth key"
3. Pilih Reusable: Yes, Expiry: 1 day
4. Share key ke anggota kelompok

### 2. Jalankan Master Node (di VPS)

```bash
# Clone repository
git clone https://github.com/feb027/HybriDFS.git
cd HybriDFS

# Install dependencies
pip install -r requirements.txt

# Jalankan Master
python -m master.app

# Master berjalan di http://<TAILSCALE_IP>:5000
# Dashboard: http://<TAILSCALE_IP>:5000/dashboard
```

### 3. Jalankan Worker Node (di Local PC)

#### Windows (PowerShell):
```powershell
# Clone repository
git clone https://github.com/feb027/HybriDFS.git
cd HybriDFS

# Install dependencies
pip install -r requirements.txt

# Set environment variables
$env:WORKER_NODE_ID="nama-anda-pc"
$env:WORKER_HOST="<IP_TAILSCALE_ANDA>"
$env:WORKER_PORT="6001"
$env:MASTER_URL="http://<IP_TAILSCALE_VPS>:5000"

# Jalankan Worker
python -m worker
```

#### Linux/Mac:
```bash
# Clone dan install
git clone https://github.com/feb027/HybriDFS.git
cd HybriDFS
pip install -r requirements.txt

# Jalankan Worker
WORKER_NODE_ID="nama-anda-pc" \
WORKER_HOST="<IP_TAILSCALE_ANDA>" \
WORKER_PORT="6001" \
MASTER_URL="http://<IP_TAILSCALE_VPS>:5000" \
python -m worker
```

### 4. Akses Dashboard

Buka browser dan akses:
```
http://<IP_TAILSCALE_VPS>:5000/dashboard
```

---

## 📊 API Endpoints

### Master Node API

| Endpoint | Method | Deskripsi |
|----------|--------|-----------|
| `POST /api/heartbeat` | POST | Terima heartbeat dari worker |
| `POST /api/request_upload` | POST | Request routing untuk upload |
| `POST /api/upload_confirm` | POST | Konfirmasi upload selesai |
| `POST /api/validate_token` | POST | Validasi upload token |
| `GET /api/files` | GET | List semua file |
| `GET /api/files/<id>` | GET | Detail file |
| `DELETE /api/files/<id>` | DELETE | Hapus file |
| `GET /api/nodes` | GET | List semua worker nodes |
| `GET /api/download/<id>` | GET | Download file |
| `GET /api/benchmark` | GET | Data benchmark |
| `GET /dashboard` | GET | Web dashboard |

### Worker Node API

| Endpoint | Method | Deskripsi |
|----------|--------|-----------|
| `POST /api/store_file` | POST | Simpan file (dengan token) |
| `GET /api/download/<file_id>` | GET | Download file |
| `GET /api/health` | GET | Health check |
| `GET /api/files` | GET | List file lokal |

---

## 🧪 Testing

```bash
# Jalankan semua test
pytest

# Dengan coverage report
pytest --cov=master --cov=worker

# Test spesifik
pytest tests/property/         # Property-based tests
pytest tests/integration/      # Integration tests
```

---

## 📈 Benchmark

Sistem otomatis mencatat performa upload ke `benchmark_log.csv`:

```csv
Timestamp,FileSize_MB,UploadTime_Sec,Throughput_MBps,Target_Node
2025-12-02T08:29:59,20.0,0.019,1017.28,worker-pc-local
```

---

## ⚙️ Konfigurasi

File `config.py`:

| Parameter | Default | Deskripsi |
|-----------|---------|-----------|
| `LARGE_FILE_THRESHOLD_MB` | 10.0 | Batas ukuran file untuk routing ke worker |
| `HEARTBEAT_INTERVAL_SEC` | 10 | Interval heartbeat worker |
| `HEARTBEAT_TIMEOUT_SEC` | 15 | Timeout untuk deteksi offline |
| `TOKEN_EXPIRY_SEC` | 300 | Masa berlaku upload token |

---

## 📋 Skenario Demo

1. **Tampilkan Dashboard** - Tidak ada nodes
2. **Jalankan 4 Worker** - Masing-masing anggota jalankan worker, tampil di dashboard
3. **Upload File Kecil (<10MB)** - Masuk ke `master-local`
4. **Upload File Besar (>10MB)** - Masuk ke salah satu worker
5. **Matikan 1 Worker** - Dalam 15 detik status jadi OFFLINE
6. **Nyalakan Kembali** - Status kembali ONLINE
7. **Tunjukkan `benchmark_log.csv`** - Data throughput tercatat

---

## 📝 License

MIT License

---

## 👤 Repository

**GitHub**: [https://github.com/feb027/HybriDFS](https://github.com/feb027/HybriDFS)

# HybriDFS

**Distributed File System with Hybrid Cloud-Edge Architecture**

HybriDFS adalah sistem file terdistribusi yang menggunakan VPS sebagai Master Node untuk manajemen metadata, dan Local PC berperforma tinggi sebagai Worker Node untuk menyimpan file besar. Sistem ini mengimplementasikan Smart Routing untuk mengoptimalkan throughput penyimpanan.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      CLIENT                                  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                 MASTER NODE (VPS)                            │
│  • Smart Router (>10MB → Worker, ≤10MB → VPS)               │
│  • Node Registry & Health Check                              │
│  • Token Manager                                             │
│  • SQLite Metadata DB                                        │
│  • Web Dashboard                                             │
└─────────────────────────────────────────────────────────────┘
                            │
                    Tailscale VPN
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│  WORKER 1     │   │  WORKER 2     │   │  WORKER N     │
│  (Local PC)   │   │  (Local PC)   │   │  (Local PC)   │
│  Docker       │   │  Docker       │   │  Docker       │
└───────────────┘   └───────────────┘   └───────────────┘
```

## ✨ Features

- **Smart Routing**: File >10MB otomatis route ke Worker Node untuk throughput tinggi
- **Heartbeat System**: Worker mengirim heartbeat setiap 30 detik, node offline terdeteksi dalam 60 detik
- **Upload Tokens**: Secure token-based upload authorization
- **Web Dashboard**: Monitor node health dan file inventory
- **Automated Benchmarking**: Log throughput ke CSV untuk analisis

## 🚀 Quick Start

### Local Development

```bash
# Clone repository
git clone https://github.com/feb027/HybriDFS.git
cd HybriDFS

# Install dependencies
pip install -r requirements.txt

# Run Master Node
python -m flask run --port 5000

# Run Workers (Docker)
docker-compose up -d

# Open Dashboard
# http://localhost:5000/dashboard
```

### Production Deployment

Lihat [deploy/README.md](deploy/README.md) untuk instruksi deployment ke VPS dengan Tailscale.

## 📁 Project Structure

```
hybridfs/
├── master/                 # Master Node (VPS)
│   ├── app.py             # Flask API server
│   ├── router.py          # Smart routing logic
│   ├── registry.py        # Worker node registry
│   ├── token_manager.py   # Upload token management
│   ├── benchmark.py       # Performance logging
│   └── scheduler.py       # Background health check
│
├── worker/                 # Worker Node (Local PC)
│   ├── app.py             # Flask API server
│   ├── heartbeat.py       # Heartbeat service
│   └── storage.py         # File storage
│
├── tests/                  # Test suite
│   ├── property/          # Property-based tests (Hypothesis)
│   └── integration/       # Integration tests
│
├── docker/                 # Docker configurations
├── deploy/                 # Deployment guides
└── scripts/               # Utility scripts
```

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=master --cov=worker

# Run specific test categories
pytest -m property      # Property-based tests
pytest -m integration   # Integration tests
```

## 📊 API Endpoints

### Master Node

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/heartbeat` | POST | Receive worker heartbeat |
| `/api/request_upload` | POST | Request upload routing |
| `/api/upload_confirm` | POST | Confirm upload completion |
| `/api/files` | GET | List all files |
| `/api/nodes` | GET | List all worker nodes |
| `/dashboard` | GET | Web dashboard |

### Worker Node

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/store_file` | POST | Store file with token |
| `/api/download/<file_id>` | GET | Download file |
| `/api/health` | GET | Health check |

## 🔧 Configuration

Copy `.env.example` to `.env` and configure:

```env
FLASK_ENV=development
MASTER_URL=http://localhost:5000
WORKER_NODE_ID=worker-1
WORKER_PORT=6001
```

## 📈 Benchmark

```bash
# Create test file and run benchmark
python scripts/benchmark_upload.py --create-test-file 100 --master-url http://localhost:5000
```

## 📝 License

MIT License

## 👤 Author

Febnawan Fatur Rochman ([@feb027](https://github.com/feb027))

# Product Requirements Document (PRD)
**Project Name:** High-Performance Distributed File Storage with Hybrid Cloud-Edge Architecture
**Team:** Kelompok 3 (4 Members)
**Target Deadline:** 1 Week
**Tech Stack:** Python 3.9+, Flask, SQLite, Docker, Tailscale/ZeroTier

---

## 1. Overview
A distributed file system (DFS) that implements a **Hybrid Cloud-Edge Architecture**. It utilizes a generic VPS (Master Node) for metadata management and accessibility, while leveraging high-spec Local PCs (Worker Nodes) for storing heavy data. The goal is to demonstrate **Smart Routing** to optimize storage throughput and cost.

## 2. Architecture Diagram (Mermaid)
AI Coding Instruction: Use this flow to understand the logic.
```mermaid
sequenceDiagram
    participant Client as Client (User)
    participant Master as Master Node (VPS)
    participant Worker as Worker Node (Local PC)
    
    Note over Worker: 1. Register to Master (Heartbeat)
    Worker->>Master: POST /register (IP, Port, Storage)
    
    Note over Client: 2. User Uploads 1GB File
    Client->>Master: POST /upload/request (Filename, Size)
    Master->>Master: Check Active Workers & Latency
    Master-->>Client: Response: "Upload directly to Worker A (IP: 100.x.x.x)"
    
    Note over Client: 3. Smart Routing (Hybrid)
    Client->>Worker: POST /upload/data (File Bytes)
    Worker-->>Client: Upload Success
    
    Note over Worker: 4. Acknowledge
    Worker->>Master: POST /upload/confirm (FileID stored)
````

-----

## 3\. Features Scope (Features In)

### Core Modules

  * **[M-01] Master Node (Orchestrator):**
      * Maintains a Registry of active Worker Nodes.
      * Stores File Metadata (Filename, Size, Which Worker has it).
      * **Smart Decision Logic:** If file \> 10MB, direct to Local Worker. If file \< 10MB, allow upload to VPS (optional/comparison).
  * **[M-02] Worker Node (Storage Engine):**
      * Runs in Docker.
      * Receives raw file data from Client.
      * Sends "Heartbeat" every 30 seconds to Master ("I am alive").
  * **[M-03] Automated Benchmarking (Critical for Grade):**
      * System must create a `benchmark_log.csv` file.
      * Records: `Timestamp`, `FileSize_MB`, `UploadTime_Sec`, `Throughput_MBps`, `Target_Node`.

### User Interface (Bonus)

  * **[UI-01] Web Dashboard:**
      * Simple HTML/Streamlit page showing Active Nodes (Green/Red).
      * Table of uploaded files with "Download" buttons.

-----

## 4\. API Contract (Communication Standard)

**Strict Requirement:** Both Master and Worker must adhere to these JSON formats.

### A. Worker to Master

**1. Heartbeat / Register**

  * **Endpoint:** `POST http://<MASTER_IP>:5000/api/heartbeat`
  * **Payload:**
    ```json
    {
      "node_id": "worker-pc-01",
      "node_ip": "100.x.x.x",  // Tailscale IP
      "port": 6000,
      "free_space_gb": 120.5
    }
    ```

### B. Client to Master

**2. Request Upload**

  * **Endpoint:** `POST http://<MASTER_IP>:5000/api/request_upload`
  * **Payload:** `{"filename": "dataset.zip", "size_mb": 1024}`
  * **Response (Smart Route):**
    ```json
    {
      "action": "direct_transfer",
      "target_node_ip": "100.x.x.x",
      "target_port": 6000,
      "upload_token": "abc-123"
    }
    ```

### C. Client to Worker

**3. Perform Upload**

  * **Endpoint:** `POST http://<WORKER_IP>:6000/api/store_file`
  * **Form-Data:** `file=<binary_data>`, `token=abc-123`

-----

## 5\. Database Schema (SQLite)

Use a single `metadata.db` file on the Master Node.

**Table: nodes**

  * `node_id` (PK, Text)
  * `ip_address` (Text)
  * `status` (Text: 'ONLINE', 'OFFLINE')
  * `last_heartbeat` (Datetime)

**Table: files**

  * `file_id` (PK, AutoIncrement)
  * `filename` (Text)
  * `size_mb` (Float)
  * `stored_on_node` (FK -\> nodes.node\_id)
  * `upload_timestamp` (Datetime)

-----

## 6\. Success Metrics & Experiment Plan

To satisfy the exam rubric:

1.  **Throughput Test:** Compare uploading a 500MB file to VPS directly vs. via Worker Node.
      * *Goal:* Worker Node throughput \> 10x VPS throughput.
2.  **Scalability Test:** Run 2 Worker containers on the PC (`worker1` port 6001, `worker2` port 6002). Check if Master detects both.
3.  **Fault Tolerance:** Kill the Docker container for `worker1`. Master dashboard should show it as "OFFLINE" within 1 minute.

-----

## 7\. Open Issues

  * **Connectivity:** All team members must be on the same Tailscale network for the demo to work remotely.
  * **File Consistency:** For this version, we do not implement complex file sharding (splitting 1 file into 10 pieces) to reduce complexity. We use "Whole File Placement" strategy.
#!/usr/bin/env python
"""
Script untuk benchmark upload throughput HybriDFS.
Membandingkan upload via Worker Node vs langsung ke VPS.

Usage:
    python scripts/benchmark_upload.py --master-url http://100.64.0.1:5000 --file testfile.bin
"""
import argparse
import os
import time
import requests
import sys


def create_test_file(filepath: str, size_mb: int):
    """Buat file test dengan ukuran tertentu."""
    print(f"Membuat file test {size_mb}MB...")
    
    chunk_size = 1024 * 1024  # 1MB chunks
    with open(filepath, 'wb') as f:
        for _ in range(size_mb):
            f.write(os.urandom(chunk_size))
    
    print(f"File test dibuat: {filepath}")


def get_file_size_mb(filepath: str) -> float:
    """Dapatkan ukuran file dalam MB."""
    return os.path.getsize(filepath) / (1024 * 1024)


def request_upload(master_url: str, filename: str, size_mb: float) -> dict:
    """Request upload token dari Master."""
    resp = requests.post(
        f"{master_url}/api/request_upload",
        json={'filename': filename, 'size_mb': size_mb},
        timeout=30
    )
    
    if resp.status_code != 200:
        raise Exception(f"Request upload gagal: {resp.text}")
    
    return resp.json()


def upload_to_worker(worker_url: str, token: str, filepath: str) -> dict:
    """Upload file ke Worker Node."""
    with open(filepath, 'rb') as f:
        files = {'file': (os.path.basename(filepath), f)}
        headers = {'X-Upload-Token': token}
        
        start_time = time.time()
        resp = requests.post(
            f"{worker_url}/api/store_file",
            files=files,
            headers=headers,
            timeout=600  # 10 menit timeout untuk file besar
        )
        elapsed = time.time() - start_time
    
    if resp.status_code != 201:
        raise Exception(f"Upload gagal: {resp.text}")
    
    result = resp.json()
    result['elapsed_time'] = elapsed
    return result


def run_benchmark(master_url: str, filepath: str):
    """Jalankan benchmark upload."""
    filename = os.path.basename(filepath)
    size_mb = get_file_size_mb(filepath)
    
    print(f"\n{'='*60}")
    print(f"HybriDFS Upload Benchmark")
    print(f"{'='*60}")
    print(f"File: {filename}")
    print(f"Size: {size_mb:.2f} MB")
    print(f"Master URL: {master_url}")
    print(f"{'='*60}\n")
    
    # 1. Request upload token
    print("1. Requesting upload token...")
    try:
        routing = request_upload(master_url, filename, size_mb)
    except Exception as e:
        print(f"   ERROR: {e}")
        return
    
    print(f"   Action: {routing['action']}")
    
    if routing['action'] == 'direct_transfer':
        worker_ip = routing['target_node_ip']
        worker_port = routing['target_port']
        token = routing['upload_token']
        worker_url = f"http://{worker_ip}:{worker_port}"
        
        print(f"   Target Worker: {worker_url}")
        print(f"   Token: {token[:20]}...")
        
        # 2. Upload ke Worker
        print("\n2. Uploading to Worker Node...")
        try:
            result = upload_to_worker(worker_url, token, filepath)
            elapsed = result['elapsed_time']
            throughput = size_mb / elapsed
            
            print(f"   ✓ Upload berhasil!")
            print(f"   File ID: {result.get('file_id', 'N/A')}")
            print(f"   Upload Time: {elapsed:.2f} seconds")
            print(f"   Throughput: {throughput:.2f} MB/s")
        except Exception as e:
            print(f"   ERROR: {e}")
            return
    else:
        print("   File kecil, akan di-upload ke Master (local_upload)")
        print("   Untuk benchmark, gunakan file > 10MB")
        return
    
    # 3. Summary
    print(f"\n{'='*60}")
    print("BENCHMARK RESULTS")
    print(f"{'='*60}")
    print(f"File Size:    {size_mb:.2f} MB")
    print(f"Upload Time:  {elapsed:.2f} seconds")
    print(f"Throughput:   {throughput:.2f} MB/s")
    print(f"{'='*60}")
    
    # Cek benchmark log di Master
    print("\nCek benchmark_log.csv di Master untuk hasil lengkap.")


def main():
    parser = argparse.ArgumentParser(description='HybriDFS Upload Benchmark')
    parser.add_argument('--master-url', default='http://localhost:5000',
                        help='Master Node URL (default: http://localhost:5000)')
    parser.add_argument('--file', help='File to upload')
    parser.add_argument('--create-test-file', type=int, metavar='SIZE_MB',
                        help='Create test file with specified size in MB')
    
    args = parser.parse_args()
    
    # Buat test file jika diminta
    if args.create_test_file:
        filepath = f"testfile_{args.create_test_file}mb.bin"
        create_test_file(filepath, args.create_test_file)
        if not args.file:
            args.file = filepath
    
    if not args.file:
        print("Error: Specify --file or --create-test-file")
        parser.print_help()
        sys.exit(1)
    
    if not os.path.exists(args.file):
        print(f"Error: File not found: {args.file}")
        sys.exit(1)
    
    run_benchmark(args.master_url, args.file)


if __name__ == '__main__':
    main()

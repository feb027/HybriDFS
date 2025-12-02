#!/usr/bin/env python
"""
Script untuk testing Docker Compose multi-worker setup.
Jalankan Master Node terlebih dahulu sebelum menjalankan script ini.

Usage:
    1. Start Master Node: python -m flask run --port 5000
    2. Start Workers: docker-compose up -d
    3. Run this script: python scripts/test_docker_compose.py
"""
import requests
import time
import sys


MASTER_URL = "http://localhost:5000"


def check_master_running():
    """Cek apakah Master Node sudah running."""
    try:
        resp = requests.get(f"{MASTER_URL}/api/nodes", timeout=5)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def get_nodes():
    """Ambil list nodes dari Master."""
    try:
        resp = requests.get(f"{MASTER_URL}/api/nodes", timeout=5)
        if resp.status_code == 200:
            return resp.json().get('nodes', [])
    except requests.RequestException as e:
        print(f"Error: {e}")
    return []


def test_scalability():
    """Test 14.1: Verifikasi 2 worker containers terdeteksi."""
    print("\n" + "="*60)
    print("TEST 14.1: Scalability dengan 2 Worker Containers")
    print("="*60)
    
    print("\nMenunggu workers register ke master...")
    
    # Tunggu sampai 60 detik untuk workers register
    max_wait = 60
    start = time.time()
    
    while time.time() - start < max_wait:
        nodes = get_nodes()
        online_nodes = [n for n in nodes if n['status'] == 'ONLINE']
        
        print(f"  Nodes terdaftar: {len(nodes)}, ONLINE: {len(online_nodes)}")
        
        if len(online_nodes) >= 2:
            print("\n✓ PASSED: 2 worker nodes terdeteksi dan ONLINE")
            for node in online_nodes:
                print(f"  - {node['node_id']}: {node['ip_address']}:{node['port']} ({node['status']})")
            return True
        
        time.sleep(5)
    
    print("\n✗ FAILED: Tidak cukup worker nodes yang ONLINE")
    print(f"  Expected: 2, Got: {len([n for n in get_nodes() if n['status'] == 'ONLINE'])}")
    return False


def test_fault_tolerance(worker_to_stop='worker1'):
    """Test 14.2: Verifikasi node jadi OFFLINE setelah container stop."""
    print("\n" + "="*60)
    print("TEST 14.2: Fault Tolerance - Stop Container")
    print("="*60)
    
    # Cek status awal
    nodes = get_nodes()
    worker_node = None
    for n in nodes:
        if worker_to_stop in n['node_id']:
            worker_node = n
            break
    
    if not worker_node:
        print(f"\n✗ FAILED: Worker '{worker_to_stop}' tidak ditemukan")
        return False
    
    print(f"\nStatus awal {worker_node['node_id']}: {worker_node['status']}")
    
    if worker_node['status'] != 'ONLINE':
        print(f"✗ FAILED: Worker harus ONLINE sebelum test")
        return False
    
    print(f"\n>>> Silakan stop container '{worker_to_stop}' dengan command:")
    print(f"    docker-compose stop {worker_to_stop}")
    print("\nMenunggu input (tekan Enter setelah stop container)...")
    input()
    
    print("Menunggu node jadi OFFLINE (max 90 detik)...")
    
    max_wait = 90
    start = time.time()
    
    while time.time() - start < max_wait:
        nodes = get_nodes()
        for n in nodes:
            if worker_to_stop in n['node_id']:
                if n['status'] == 'OFFLINE':
                    elapsed = time.time() - start
                    print(f"\n✓ PASSED: {n['node_id']} jadi OFFLINE dalam {elapsed:.1f} detik")
                    return True
                print(f"  Status: {n['status']} (elapsed: {time.time()-start:.0f}s)")
        time.sleep(5)
    
    print(f"\n✗ FAILED: Worker tidak jadi OFFLINE dalam 90 detik")
    return False


def main():
    print("="*60)
    print("HybriDFS Docker Compose Testing")
    print("="*60)
    
    # Cek Master running
    print("\nMengecek Master Node...")
    if not check_master_running():
        print("✗ Master Node tidak running!")
        print("  Jalankan: python -m flask run --port 5000")
        sys.exit(1)
    print("✓ Master Node running")
    
    # Cek Docker containers
    print("\nPastikan Docker containers sudah running:")
    print("  docker-compose up -d")
    print("\nTekan Enter untuk mulai testing...")
    input()
    
    # Run tests
    results = []
    
    results.append(("14.1 Scalability", test_scalability()))
    results.append(("14.2 Fault Tolerance", test_fault_tolerance()))
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    
    all_passed = True
    for name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"  {name}: {status}")
        if not passed:
            all_passed = False
    
    print("\n" + "="*60)
    if all_passed:
        print("Semua test PASSED!")
    else:
        print("Ada test yang FAILED")
    print("="*60)
    
    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(main())

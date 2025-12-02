"""
Worker Node Flask API HybriDFS.
Menangani penyimpanan file dan download.
"""
import os
import time
import logging
from datetime import datetime
from typing import Optional

from flask import Flask, jsonify, request, send_file
import requests

from config import get_config
from worker.storage import FileStorage
from worker.heartbeat import HeartbeatService


logger = logging.getLogger(__name__)


def create_app(config_name: str = None, storage: FileStorage = None) -> Flask:
    """Factory function untuk buat Flask app Worker Node."""
    app = Flask(__name__)
    config = get_config(config_name)
    app.config.from_object(config)
    
    # Konfigurasi worker dari environment
    node_id = os.getenv('WORKER_NODE_ID', 'worker-1')
    node_ip = os.getenv('WORKER_HOST', '127.0.0.1')
    node_port = int(os.getenv('WORKER_PORT', '6001'))
    master_url = os.getenv('MASTER_URL', 'http://127.0.0.1:5000')
    storage_path = os.getenv('STORAGE_PATH', './storage')
    
    if storage is None:
        storage = FileStorage(storage_path)
    
    app.storage = storage
    app.node_id = node_id
    app.node_ip = node_ip
    app.node_port = node_port
    app.master_url = master_url
    
    # Heartbeat service (tidak auto-start di testing)
    app.heartbeat_service = None
    if not config.TESTING:
        app.heartbeat_service = HeartbeatService(
            master_url=master_url,
            node_id=node_id,
            node_ip=node_ip,
            node_port=node_port,
            storage=storage,
            interval=config.HEARTBEAT_INTERVAL_SEC
        )

    @app.route('/api/store_file', methods=['POST'])
    def store_file():
        """Terima dan simpan file dari client."""
        # Validasi token
        token = request.headers.get('X-Upload-Token') or request.form.get('token')
        
        if not token:
            return jsonify({
                'error': 'Unauthorized',
                'code': 'INVALID_TOKEN'
            }), 401
        
        # Validasi token ke Master Node
        token_valid, token_data = _validate_token_with_master(app.master_url, token)
        
        if not token_valid:
            return jsonify({
                'error': 'Unauthorized',
                'code': 'INVALID_TOKEN'
            }), 401
        
        # Ambil file dari request
        if 'file' not in request.files:
            return jsonify({
                'error': 'No file provided',
                'code': 'NO_FILE'
            }), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({
                'error': 'No file selected',
                'code': 'NO_FILE'
            }), 400
        
        # Baca file data
        start_time = time.time()
        file_data = file.read()
        
        # Simpan file
        try:
            file_id = storage.store_file(file_data, file.filename)
        except Exception as e:
            logger.error(f"Gagal menyimpan file: {e}")
            return jsonify({
                'error': 'Storage error',
                'code': 'STORAGE_ERROR'
            }), 500
        
        upload_time = time.time() - start_time
        size_mb = len(file_data) / (1024 * 1024)
        
        # Kirim konfirmasi ke Master
        confirm_success = _send_upload_confirmation(
            master_url=app.master_url,
            token=token,
            filename=file.filename,
            size_mb=size_mb,
            stored_on_node=app.node_id,
            upload_time_sec=upload_time
        )
        
        if not confirm_success:
            logger.warning("Gagal mengirim konfirmasi ke Master, tapi file sudah tersimpan")
        
        return jsonify({
            'status': 'ok',
            'file_id': file_id,
            'filename': file.filename,
            'size_mb': round(size_mb, 2),
            'upload_time_sec': round(upload_time, 3)
        }), 201

    @app.route('/api/download/<file_id>', methods=['GET'])
    def download_file(file_id: str):
        """Download file berdasarkan file_id."""
        # Cek apakah file ada
        if not storage.file_exists(file_id):
            return jsonify({
                'error': 'File not found',
                'code': 'FILE_NOT_FOUND'
            }), 404
        
        # Ambil nama file asli
        filename = storage.get_filename(file_id) or file_id
        
        # Ambil file data
        file_data = storage.get_file(file_id)
        if file_data is None:
            return jsonify({
                'error': 'File not found',
                'code': 'FILE_NOT_FOUND'
            }), 404
        
        # Kirim file sebagai response
        from io import BytesIO
        return send_file(
            BytesIO(file_data),
            download_name=filename,
            as_attachment=True
        )

    @app.route('/api/health', methods=['GET'])
    def health_check():
        """Health check endpoint."""
        return jsonify({
            'status': 'ok',
            'node_id': app.node_id,
            'free_space_gb': round(storage.get_free_space_gb(), 2)
        }), 200

    @app.route('/api/files', methods=['GET'])
    def list_local_files():
        """List semua file yang tersimpan di worker ini."""
        file_ids = storage.list_files()
        
        files = []
        for file_id in file_ids:
            filename = storage.get_filename(file_id)
            size = storage.get_file_size(file_id)
            files.append({
                'file_id': file_id,
                'filename': filename,
                'size_bytes': size
            })
        
        return jsonify({'files': files}), 200
    
    return app


def _validate_token_with_master(master_url: str, token: str) -> tuple:
    """
    Validasi token dengan Master Node.
    Return (is_valid, token_data).
    """
    try:
        response = requests.post(
            f"{master_url}/api/validate_token",
            json={'token': token},
            timeout=10
        )
        
        if response.status_code == 200:
            return True, response.json()
        return False, None
    except requests.RequestException as e:
        logger.error(f"Gagal validasi token ke Master: {e}")
        return False, None


def _send_upload_confirmation(
    master_url: str,
    token: str,
    filename: str,
    size_mb: float,
    stored_on_node: str,
    upload_time_sec: float
) -> bool:
    """Kirim konfirmasi upload ke Master Node."""
    payload = {
        'token': token,
        'filename': filename,
        'size_mb': size_mb,
        'stored_on_node': stored_on_node,
        'upload_time_sec': upload_time_sec
    }
    
    # Retry 3 kali dengan interval 2 detik
    for attempt in range(3):
        try:
            response = requests.post(
                f"{master_url}/api/upload_confirm",
                json=payload,
                timeout=10
            )
            
            if response.status_code in (200, 201):
                return True
            
            logger.warning(f"Konfirmasi ditolak: {response.status_code}")
        except requests.RequestException as e:
            logger.warning(f"Konfirmasi gagal (attempt {attempt + 1}): {e}")
            if attempt < 2:
                time.sleep(2)
    
    return False


def start_worker():
    """Start worker node dengan heartbeat service."""
    app = create_app('development')
    
    # Start heartbeat service
    if app.heartbeat_service:
        # Kirim registrasi awal
        app.heartbeat_service.send_registration()
        # Start background heartbeat
        app.heartbeat_service.start()
    
    return app


if __name__ == '__main__':
    app = start_worker()
    port = int(os.getenv('WORKER_PORT', '6001'))
    app.run(host='0.0.0.0', port=port, debug=True)

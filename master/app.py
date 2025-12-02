"""
Master Node Flask API HybriDFS.
"""
import os
import time
import uuid
from datetime import datetime
from typing import Optional

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from config import get_config
from master.benchmark import BenchmarkLogger
from master.database import Database
from master.models import FileMetadata, validate_registration_request
from master.registry import NodeRegistry
from master.router import SmartRouter
from master.scheduler import HealthCheckScheduler
from master.token_manager import TokenManager


def create_app(config_name: str = None, db: Database = None) -> Flask:
    """Factory function untuk buat Flask app."""
    app = Flask(__name__)
    config = get_config(config_name)
    app.config.from_object(config)
    
    if db is None:
        db = Database(config.DATABASE_PATH)
        db.initialize()
    
    registry = NodeRegistry(db, config.HEARTBEAT_TIMEOUT_SEC)
    token_manager = TokenManager(db, config.TOKEN_EXPIRY_SEC)
    router = SmartRouter(registry, token_manager)
    benchmark_logger = BenchmarkLogger(config.BENCHMARK_LOG_PATH)
    
    app.db = db
    app.registry = registry
    app.token_manager = token_manager
    app.router = router
    app.benchmark_logger = benchmark_logger
    
    # Health check scheduler (tidak auto-start di testing)
    app.health_scheduler = None
    if not config.TESTING:
        app.health_scheduler = HealthCheckScheduler(
            registry=registry,
            interval=config.HEARTBEAT_INTERVAL_SEC
        )
        app.health_scheduler.start()

    @app.route('/api/heartbeat', methods=['POST'])
    def heartbeat():
        """Terima heartbeat dari worker node."""
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Invalid payload', 'code': 'INVALID_PAYLOAD'}), 400
        
        is_valid, error_msg = validate_registration_request(data)
        if not is_valid:
            return jsonify({'error': error_msg, 'code': 'INVALID_PAYLOAD'}), 400
        
        node_id = data['node_id']
        node_ip = data['node_ip']
        port = data['port']
        free_space_gb = data['free_space_gb']
        
        existing_node = registry.get_node(node_id)
        
        if existing_node:
            registry.update_heartbeat(node_id, free_space_gb)
            return jsonify({'status': 'ok', 'message': 'Heartbeat updated'}), 200
        else:
            registry.register_node(node_id, node_ip, port, free_space_gb)
            return jsonify({'status': 'ok', 'message': 'Node registered'}), 201

    @app.route('/api/request_upload', methods=['POST'])
    def request_upload():
        """Handle request upload, tentukan target berdasarkan ukuran file."""
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Invalid payload', 'code': 'INVALID_PAYLOAD'}), 400
        
        filename = data.get('filename')
        size_mb = data.get('size_mb')
        
        if not filename or not isinstance(filename, str):
            return jsonify({'error': 'filename is required', 'code': 'INVALID_PAYLOAD'}), 400
        
        if size_mb is None or not isinstance(size_mb, (int, float)) or size_mb <= 0:
            return jsonify({'error': 'size_mb must be positive number', 'code': 'INVALID_PAYLOAD'}), 400
        
        decision = router.decide_target(filename, size_mb)
        
        if decision is None:
            return jsonify({'error': 'No worker nodes available', 'code': 'NO_WORKERS'}), 503
        
        return jsonify(decision.to_dict()), 200

    @app.route('/api/upload_confirm', methods=['POST'])
    def upload_confirm():
        """Konfirmasi upload, simpan metadata dan log benchmark."""
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Invalid payload', 'code': 'INVALID_PAYLOAD'}), 400
        
        token = data.get('token')
        filename = data.get('filename')
        size_mb = data.get('size_mb')
        stored_on_node = data.get('stored_on_node')
        upload_time_sec = data.get('upload_time_sec', 0)
        
        if not all([token, filename, size_mb, stored_on_node]):
            return jsonify({'error': 'Missing required fields', 'code': 'INVALID_PAYLOAD'}), 400
        
        upload_token = token_manager.validate_token(token)
        if not upload_token:
            return jsonify({'error': 'Invalid or expired token', 'code': 'INVALID_TOKEN'}), 401
        
        token_manager.invalidate_token(token)
        
        now = datetime.now()
        with db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO files (filename, size_mb, stored_on_node, upload_timestamp)
                VALUES (?, ?, ?, ?)
            ''', (filename, size_mb, stored_on_node, now))
            file_id = cursor.lastrowid
        
        if upload_time_sec > 0:
            benchmark_logger.log_upload(size_mb, upload_time_sec, stored_on_node)
        
        return jsonify({'status': 'ok', 'file_id': file_id, 'message': 'Upload confirmed'}), 201

    @app.route('/api/files', methods=['GET'])
    def list_files():
        """List semua file yang tersimpan."""
        rows = db.fetch_all("SELECT * FROM files ORDER BY upload_timestamp DESC")
        
        files = []
        for row in rows:
            upload_ts = _parse_datetime(row['upload_timestamp'])
            file_meta = FileMetadata(
                file_id=row['file_id'],
                filename=row['filename'],
                size_mb=row['size_mb'],
                stored_on_node=row['stored_on_node'],
                upload_timestamp=upload_ts
            )
            files.append(file_meta.to_dict())
        
        return jsonify({'files': files}), 200
    
    @app.route('/api/files/<int:file_id>', methods=['GET'])
    def get_file(file_id: int):
        """Ambil detail file berdasarkan ID."""
        row = db.fetch_one("SELECT * FROM files WHERE file_id = ?", (file_id,))
        
        if not row:
            return jsonify({'error': 'File not found', 'code': 'FILE_NOT_FOUND'}), 404
        
        upload_ts = _parse_datetime(row['upload_timestamp'])
        file_meta = FileMetadata(
            file_id=row['file_id'],
            filename=row['filename'],
            size_mb=row['size_mb'],
            stored_on_node=row['stored_on_node'],
            upload_timestamp=upload_ts
        )
        
        result = file_meta.to_dict()
        
        node = registry.get_node(row['stored_on_node'])
        if node:
            result['node_info'] = {
                'ip_address': node.ip_address,
                'port': node.port,
                'status': node.status
            }
        
        return jsonify(result), 200

    @app.route('/api/nodes', methods=['GET'])
    def list_nodes():
        """List semua worker nodes."""
        nodes = registry.get_all_nodes()
        
        result = []
        for node in nodes:
            result.append({
                'node_id': node.node_id,
                'ip_address': node.ip_address,
                'port': node.port,
                'free_space_gb': node.free_space_gb,
                'status': node.status,
                'last_heartbeat': node.last_heartbeat.isoformat() if node.last_heartbeat else None
            })
        
        return jsonify({'nodes': result}), 200

    @app.route('/dashboard', methods=['GET'])
    def dashboard():
        """Web dashboard untuk monitoring nodes dan files."""
        # Ambil semua nodes
        nodes = registry.get_all_nodes()
        nodes_data = []
        for node in nodes:
            nodes_data.append({
                'node_id': node.node_id,
                'ip_address': node.ip_address,
                'port': node.port,
                'free_space_gb': node.free_space_gb,
                'status': node.status,
                'last_heartbeat': node.last_heartbeat.strftime('%Y-%m-%d %H:%M:%S') if node.last_heartbeat else None
            })
        
        # Ambil semua files
        rows = db.fetch_all("SELECT * FROM files ORDER BY upload_timestamp DESC")
        files_data = []
        for row in rows:
            upload_ts = _parse_datetime(row['upload_timestamp'])
            files_data.append({
                'file_id': row['file_id'],
                'filename': row['filename'],
                'size_mb': row['size_mb'],
                'stored_on_node': row['stored_on_node'],
                'upload_timestamp': upload_ts.strftime('%Y-%m-%d %H:%M:%S') if upload_ts else '-'
            })
        
        return render_template('dashboard.html', nodes=nodes_data, files=files_data)

    @app.route('/api/validate_token', methods=['POST'])
    def validate_token():
        """Validasi upload token dari Worker Node."""
        data = request.get_json()
        
        if not data or 'token' not in data:
            return jsonify({'error': 'Token required', 'code': 'INVALID_PAYLOAD'}), 400
        
        token = data['token']
        upload_token = token_manager.validate_token(token)
        
        if not upload_token:
            return jsonify({'error': 'Invalid or expired token', 'code': 'INVALID_TOKEN'}), 401
        
        return jsonify({
            'valid': True,
            'filename': upload_token.filename,
            'target_node': upload_token.target_node
        }), 200

    @app.route('/api/store_file_local', methods=['POST'])
    def store_file_local():
        """Upload file kecil langsung ke Master Node."""
        token = request.headers.get('X-Upload-Token') or request.form.get('token')
        
        if not token:
            return jsonify({'error': 'Unauthorized', 'code': 'INVALID_TOKEN'}), 401
        
        upload_token = token_manager.validate_token(token)
        if not upload_token:
            return jsonify({'error': 'Invalid or expired token', 'code': 'INVALID_TOKEN'}), 401
        
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided', 'code': 'NO_FILE'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected', 'code': 'NO_FILE'}), 400
        
        start_time = time.time()
        
        # Buat storage directory jika belum ada
        storage_path = os.path.join(os.path.dirname(__file__), '..', 'master_storage')
        os.makedirs(storage_path, exist_ok=True)
        
        # Generate unique file ID
        file_id = str(uuid.uuid4())
        filename = secure_filename(file.filename)
        file_path = os.path.join(storage_path, f"{file_id}_{filename}")
        
        # Simpan file
        file.save(file_path)
        file_size = os.path.getsize(file_path)
        size_mb = file_size / (1024 * 1024)
        
        upload_time = time.time() - start_time
        
        # Invalidate token
        token_manager.invalidate_token(token)
        
        # Simpan metadata
        now = datetime.now()
        with db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO files (filename, size_mb, stored_on_node, upload_timestamp)
                VALUES (?, ?, ?, ?)
            ''', (filename, size_mb, 'vps-singapore', now))
            db_file_id = cursor.lastrowid
        
        # Log benchmark
        if upload_time > 0:
            benchmark_logger.log_upload(size_mb, upload_time, 'vps-singapore')
        
        return jsonify({
            'status': 'ok',
            'file_id': file_id,
            'filename': filename,
            'size_mb': round(size_mb, 2),
            'upload_time_sec': round(upload_time, 3)
        }), 201

    @app.route('/api/files/<int:file_id>', methods=['DELETE'])
    def delete_file(file_id: int):
        """Hapus file dari database (metadata only)."""
        row = db.fetch_one("SELECT * FROM files WHERE file_id = ?", (file_id,))
        
        if not row:
            return jsonify({'error': 'File not found', 'code': 'FILE_NOT_FOUND'}), 404
        
        # Hapus dari database
        with db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM files WHERE file_id = ?", (file_id,))
        
        return jsonify({'status': 'ok', 'message': 'File deleted'}), 200

    @app.route('/api/download/<int:file_id>', methods=['GET'])
    def download_file_proxy(file_id: int):
        """Proxy download untuk file dari worker atau vps-singapore."""
        row = db.fetch_one("SELECT * FROM files WHERE file_id = ?", (file_id,))
        
        if not row:
            return jsonify({'error': 'File not found', 'code': 'FILE_NOT_FOUND'}), 404
        
        filename = row['filename']
        stored_on = row['stored_on_node']
        
        # Jika file di vps-singapore (master node)
        if stored_on == 'vps-singapore':
            storage_path = os.path.join(os.path.dirname(__file__), '..', 'master_storage')
            # Cari file dengan pattern file_id_filename
            for f in os.listdir(storage_path):
                if f.endswith(f"_{filename}"):
                    return send_file(
                        os.path.join(storage_path, f),
                        download_name=filename,
                        as_attachment=True
                    )
            return jsonify({'error': 'File not found on disk', 'code': 'FILE_NOT_FOUND'}), 404
        
        # Jika file di worker node, return info untuk redirect
        node = registry.get_node(stored_on)
        if not node:
            return jsonify({'error': 'Storage node not found', 'code': 'NODE_NOT_FOUND'}), 404
        
        return jsonify({
            'redirect': True,
            'download_url': f"http://{node.ip_address}:{node.port}/api/download/{filename}",
            'node_status': node.status
        }), 200

    @app.route('/api/benchmark', methods=['GET'])
    def get_benchmark():
        """Ambil data benchmark."""
        entries = benchmark_logger.get_entries()
        result = []
        for entry in entries:
            result.append({
                'timestamp': entry.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                'size_mb': entry.file_size_mb,
                'upload_time': entry.upload_time_sec,
                'throughput': entry.throughput_mbps,
                'target_node': entry.target_node
            })
        return jsonify({'entries': result}), 200
    
    def _parse_datetime(value) -> Optional[datetime]:
        """Parse datetime dari SQLite."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        try:
            return datetime.fromisoformat(str(value))
        except (ValueError, TypeError):
            try:
                return datetime.strptime(str(value), '%Y-%m-%d %H:%M:%S.%f')
            except ValueError:
                return datetime.strptime(str(value), '%Y-%m-%d %H:%M:%S')
    
    return app


if __name__ == '__main__':
    app = create_app('development')
    app.run(host='0.0.0.0', port=5000, debug=True)

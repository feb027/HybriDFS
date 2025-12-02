"""
Entry point untuk menjalankan Worker Node sebagai module.
Usage: python -m worker
"""
import os
from worker.app import start_worker


if __name__ == '__main__':
    app = start_worker()
    port = int(os.getenv('WORKER_PORT', '6001'))
    app.run(host='0.0.0.0', port=port, debug=False)

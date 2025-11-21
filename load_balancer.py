from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
import json
from threading import Thread, Lock
from collections import deque
import time
from datetime import datetime
import sys
import os

project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(project_root, "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

try:
    import django

    django.setup()
except Exception as _e:
    print(f"Django setup warning: {_e}")

from django.conf import settings

MAIN_DB_SERVER_URL = "http://127.0.0.1:8000"

BACKEND_SERVERS = [
    {"url": "http://127.0.0.1:8001"},
    {"url": "http://127.0.0.1:8002"},
]

task_queue = deque()
queue_lock = Lock()


class SmartLoadBalancerHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        sys.stdout.write(
            "%s - [%s] %s\n"
            % (self.address_string(), self.log_date_time_string(), format % args)
        )

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self.proxy_request("GET")

    def do_POST(self):
        self.proxy_request("POST")

    def do_PUT(self):
        self.proxy_request("PUT")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors_headers()
        self.end_headers()

    def send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")

    def is_task_creation_request(self):
        return self.path == "/api/tasks/" and self.command == "POST"

    def is_queue_status_request(self):
        return self.path == "/api/queue-status/" and self.command == "GET"

    def proxy_request(self, method):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length > 0 else None

        headers = {}
        for key, value in self.headers.items():
            if key.lower() not in ["host", "connection"]:
                headers[key] = value

        if self.is_queue_status_request():
            self.handle_queue_status_request()
            return

        if self.is_task_creation_request():
            self.handle_task_creation(body, headers)
            return

        backend = MAIN_DB_SERVER_URL

        try:
            response = requests.request(
                method=method,
                url=backend + self.path,
                data=body,
                headers=headers,
                timeout=300,
                allow_redirects=False,
            )

            self.send_response(response.status_code)
            self.send_cors_headers()

            for key, value in response.headers.items():
                if key.lower() not in [
                    "content-encoding",
                    "transfer-encoding",
                    "connection",
                ]:
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(response.content)

        except Exception as e:
            self.send_error(502, f"Bad Gateway: {str(e)}")
            print(f"Error: {e}")

    def handle_task_creation(self, body, headers):    
        try:
            task_data = json.loads(body.decode('utf-8'))
            number = task_data.get('number')
            
            if number is None or number < 0 or number > 100000:
                self.send_response(400)
                self.send_cors_headers()
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({
                    'error': 'Invalid number. Must be between 0 and 1,000,000'
                }).encode('utf-8'))
                return          
        except Exception as e:
            self.send_response(400)
            self.send_cors_headers()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'error': 'Invalid request'}).encode('utf-8'))
            return
        
        with queue_lock:
            task_queue.append({
                'body': body,
                'headers': headers,
                'queued_at': datetime.now(),
                'number': number
            })
            queue_position = len(task_queue)
        
        wait_time = self.estimate_wait_time(queue_position)
        
        self.send_response(202)
        self.send_cors_headers()
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        
        response_data = {
            'status': 'queued',
            'message': 'Task has been queued for processing.',
            'queue_position': queue_position,
            'estimated_wait_time': wait_time,
            'number': number
        }
        
        self.wfile.write(json.dumps(response_data).encode('utf-8'))

    def handle_queue_status_request(self):
        with queue_lock:
            queue_length = len(task_queue)

        if queue_length > 0:
            estimated_wait_time = self.estimate_wait_time(queue_length)
        else:
            estimated_wait_time = "None"

        self.send_response(200)
        self.send_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.end_headers()

        response_data = {
            "queue_length": queue_length,
            "estimated_wait_time": estimated_wait_time,
        }

        self.wfile.write(json.dumps(response_data).encode("utf-8"))

    def estimate_wait_time(self, queue_position):
        num_servers = len(BACKEND_SERVERS)
        avg_time = settings.AVERAGE_TASK_TIME

        estimated_seconds = (
            queue_position / (num_servers * settings.MAX_TASKS_PER_SERVER)
        ) * avg_time

        if estimated_seconds < 60:
            return f"{int(estimated_seconds)} seconds"
        elif estimated_seconds < 3600:
            minutes = int(estimated_seconds / 60)
            return f"{minutes} minutes"
        else:
            hours = int(estimated_seconds / 3600)
            minutes = int((estimated_seconds % 3600) / 60)
            return f"{hours} h {minutes} m"


def get_server_status(server_url):
    try:
        response = requests.get(f"{server_url}/api/server_status/", timeout=5)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"Error fetching status from {server_url}: {response.status_code}")
            return None
    except Exception as e:
        print(f"Exception fetching status from {server_url}: {e}")
        return None


def find_least_loaded_server():
    available_servers = []

    for backend in BACKEND_SERVERS:
        server_url = backend["url"]
        status = get_server_status(server_url)

        if status and status["available_slots"] > 0:
            available_servers.append((server_url, status["available_slots"]))

    if not available_servers:
        return None

    server_url, _ = min(available_servers, key=lambda x: x[1])
    return server_url


def queue_processor():
    print("Queue processor started.")

    while True:
        try:
            if not task_queue:
                time.sleep(0.5)
                continue

            with queue_lock:
                if not task_queue:
                    continue

                task = task_queue[0]
                free_server = find_least_loaded_server()

                if free_server:
                    task_queue.popleft()
                    remanining = len(task_queue)

                    print(
                        f"\nASSIGNING TASK {task['id']} TO SERVER {free_server['url']}"
                    )
                    print(f"REMAINING TASKS IN QUEUE: {remanining}")

                    try:
                        response = requests.post(
                            f"{free_server}/api/tasks/",
                            data=task["body"],
                            headers=task["headers"],
                            timeout=10,
                        )

                        if response.status_code == 201:
                            task_data = response.json()
                            task_id = task_data.get("id")
                            print(f"TASK {task_id} ASSIGNED SUCCESSFULLY.")
                        else:
                            print(
                                f"FAILED TO ASSIGN TASK {task['id']}. STATUS CODE: {response.status_code}"
                            )
                    except Exception as e:
                        print(f"REQUEST ERROR: {e}")
                        task_queue.appendleft(task)
                else:
                    time.sleep(0.5)
        except Exception as e:
            print(f"QUEUE PROCESSOR ERROR: {e}")
            time.sleep(1)


if __name__ == "__main__":
    PORT = 3000

    print("LOAD BALANCER")
    print(f"URL: http://localhost:{PORT}")
    print("BACKEND SERVERS:")

    for i, backend in enumerate(BACKEND_SERVERS):
        print(f"\tServer {i + 1}: {backend['url']}")

    print(f"Max Tasks Per Server: {settings.MAX_TASKS_PER_SERVER}")

    queue_thread = Thread(target=queue_processor, daemon=True)
    queue_thread.start()
    time.sleep(1)

    try:
        server = HTTPServer(("127.0.0.1", PORT), SmartLoadBalancerHandler)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down load balancer.")
        server.shutdown()

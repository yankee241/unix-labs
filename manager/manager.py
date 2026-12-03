import json
import os
import signal
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import redis

QUEUE = "tasks"
MAX_N = 1_000_000
TIMEOUT = 60  # секунд ожидания результата от работника

r = redis.Redis(host=os.environ.get("REDIS_HOST", "redis"), decode_responses=True)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/primes":
            self.reply(404, {"error": "use /primes?n=NUMBER"})
            return

        try:
            n = int(parse_qs(url.query)["n"][0])
            if n < 0 or n > MAX_N:
                raise ValueError
        except (KeyError, ValueError):
            self.reply(400, {"error": f"n must be an integer from 0 to {MAX_N}"})
            return

        # кладём задачу в очередь брокера и ждём результат от любого работника
        task_id = uuid.uuid4().hex
        try:
            r.lpush(QUEUE, json.dumps({"id": task_id, "n": n}))
            item = r.brpop("result:" + task_id, timeout=TIMEOUT)
        except redis.RedisError:
            self.reply(503, {"error": "broker is unavailable"})
            return
        if item is None:
            self.reply(504, {"error": "no worker answered in time"})
            return
        self.reply(200, json.loads(item[1]))


server = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)


# Штатное завершение по SIGTERM: shutdown() вызывается из отдельного потока,
# иначе он заблокируется в ожидании serve_forever()
def on_sigterm(signo, frame):
    threading.Thread(target=server.shutdown, daemon=True).start()


signal.signal(signal.SIGTERM, on_sigterm)

print("manager started on port 8000", flush=True)
server.serve_forever()
server.server_close()
print("manager stopped", flush=True)

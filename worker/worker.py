import json
import os
import signal
import socket

import redis

QUEUE = "tasks"

r = redis.Redis(host=os.environ.get("REDIS_HOST", "redis"), decode_responses=True)
name = socket.gethostname()  # имя контейнера-реплики

# Штатное завершение по SIGTERM: доделать текущую задачу и выйти
running = True


def on_sigterm(signo, frame):
    global running
    running = False


signal.signal(signal.SIGTERM, on_sigterm)


def is_prime(k):
    if k < 2:
        return False
    d = 2
    while d * d <= k:
        if k % d == 0:
            return False
        d += 1
    return True


def count_primes(n):
    """Количество простых чисел, не превосходящих n (перебор делителей)."""
    return sum(1 for k in range(n + 1) if is_prime(k))


print(f"worker {name} started", flush=True)

while running:
    # ждём задачу из очереди брокера не дольше секунды, чтобы проверять флаг running
    item = r.brpop(QUEUE, timeout=1)
    if item is None:
        continue

    task = json.loads(item[1])
    result = count_primes(task["n"])

    key = "result:" + task["id"]
    r.lpush(key, json.dumps({"n": task["n"], "primes": result, "worker": name}))
    r.expire(key, 60)
    print(f"task {task['id']}: n={task['n']} primes={result}", flush=True)

print(f"worker {name} stopped", flush=True)

"""Sandbox worker: reads jobs (one JSON per stdin line: id, code, table), runs `answer(df)` per job, writes one
JSON result per line. Run by sandbox.py under `python -I` and (on macOS) sandbox-exec with the network denied."""

import json
import random
import signal
import socket
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, sys.argv[2])  # repo root, for the shared normalizer
from scripts.eval_v2.compare import normalize_output

TIMEOUT = int(sys.argv[1])


def _no_net(*a, **k):
    raise OSError("network disabled")


socket.socket.connect = _no_net  # type: ignore[assignment]
socket.create_connection = _no_net  # type: ignore[assignment]
socket.getaddrinfo = _no_net  # type: ignore[assignment]


class _Timeout(BaseException):
    pass


def _alarm(*_):
    raise _Timeout()


signal.signal(signal.SIGALRM, _alarm)

for line in sys.stdin:
    job = json.loads(line)
    random.seed(0)
    np.random.seed(0)
    res = {"id": job["id"]}
    try:
        df = pd.read_parquet(job["table"])
        ns: dict = {"pd": pd, "np": np}
        signal.alarm(TIMEOUT)
        exec(compile(job["code"], "<oracle>", "exec"), ns)
        out = ns["answer"](df.copy())
        signal.alarm(0)
        res.update(ok=True, out=normalize_output(out))
    except _Timeout:
        res.update(ok=False, err="timeout")
    except BaseException as e:
        signal.alarm(0)
        res.update(ok=False, err=f"{type(e).__name__}: {str(e)[:200]}")
    sys.stdout.write(json.dumps(res) + "\n")
    sys.stdout.flush()

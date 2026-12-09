"""Tests the synthetic dependency chain on localhost without Docker or AWS."""
import json
import os
import pathlib
import subprocess
import socket
import sys
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

APP = pathlib.Path(__file__).resolve().parents[1] / "benchmark" / "app.py"


class BenchmarkSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.processes = []
        cls.addClassCleanup(cls.stop_processes)
        reserved = [socket.socket() for _ in range(5)]
        for sock in reserved:
            sock.bind(('127.0.0.1', 0))
        ports = [sock.getsockname()[1] for sock in reserved]
        for sock in reserved:
            sock.close()
        cls.gateway_port = ports[2]
        cls.fault_port = ports[4]
        for name, port, next_url, fault in [
            ("store", ports[0], "", "none"),
            ("backend", ports[1], f"http://127.0.0.1:{ports[0]}/work", "none"),
            ("gateway", ports[2], f"http://127.0.0.1:{ports[1]}/work", "none"),
            ("fault-store", ports[3], "", "fail"),
            ("fault-gateway", ports[4], f"http://127.0.0.1:{ports[3]}/work", "none"),
        ]:
            env = dict(os.environ, SERVICE_NAME=name, PORT=str(port), NEXT_URL=next_url, FAULT_MODE=fault)
            proc = subprocess.Popen([sys.executable, str(APP)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            cls.processes.append(proc)
        for port in ports:
            for _ in range(50):
                try:
                    with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=0.1):
                        break
                except (OSError, URLError):
                    time.sleep(0.05)
            else:
                raise RuntimeError(f"demo service on port {port} did not boot")

    @classmethod
    def stop_processes(cls):
        for process in cls.processes:
            process.terminate()
        for process in cls.processes:
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            if process.stderr:
                process.stderr.close()

    def test_successful_chain_and_metrics(self):
        with urlopen(f"http://127.0.0.1:{self.gateway_port}/work", timeout=5) as response:
            payload = json.load(response)
        self.assertEqual(payload['service'], 'gateway')
        self.assertEqual(payload['downstream']['service'], 'backend')
        self.assertEqual(payload['downstream']['downstream']['service'], 'store')
        with urlopen(f"http://127.0.0.1:{self.gateway_port}/metrics", timeout=2) as response:
            metrics = response.read().decode()
            self.assertIn('demo_requests_total{service="gateway",code="200"}', metrics)
            self.assertIn('demo_request_duration_seconds_bucket', metrics)

    def test_downstream_failure_cascades(self):
        with self.assertRaises(HTTPError) as context:
            urlopen(f"http://127.0.0.1:{self.fault_port}/work", timeout=5)
        self.assertEqual(context.exception.code, 502)


if __name__ == '__main__':
    unittest.main()

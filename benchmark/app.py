"""Small, dependency-free, THREE-service smoke-test chain, not the research AI.

Set SERVICE_NAME, NEXT_URL, OTEL_HTTP_ENDPOINT, SIMULATED_DELAY_MS and FAULT_MODE.
This synthetic store is NOT a database; replace with a real service for the paper.
"""
import json
import resource
import os
import secrets
import signal
import sys
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

NAME = os.environ.get("SERVICE_NAME", "unconfigured")
NEXT = os.environ.get("NEXT_URL", "")
OTLP = os.environ.get("OTEL_HTTP_ENDPOINT", "")
DELAY_MS = max(0, int(os.environ.get("SIMULATED_DELAY_MS", "0")))
FAULT = os.environ.get("FAULT_MODE", "none")
COUNTS = Counter()
DURATIONS = Counter()
LOCK = threading.Lock()
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)
BUCKET_COUNTS = Counter()


def trace_send(trace_id, span_id, parent_id, start, end, code):
    if not OTLP:
        return
    span = {
        "traceId": trace_id,
        "spanId": span_id,
        "name": f"{NAME} GET /work",
        "kind": 2,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
        "attributes": [
            {"key": "http.response.status_code", "value": {"intValue": str(code)}}
        ],
    }
    if parent_id:
        span["parentSpanId"] = parent_id
    data = {
        "resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": NAME}}]},
            "scopeSpans": [{"scope": {"name": "research-demo"}, "spans": [span]}],
        }]
    }
    try:
        req = Request(OTLP, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=0.2):
            pass
    except (OSError, TimeoutError):
        # Keep trace-backend outages from failing the demo workload.
        pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{NAME}] {self.address_string()} {fmt % args}", flush=True)

    def response(self, code, text, content_type="application/json"):
        data = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/healthz", "/readyz"):
            self.response(200, '{"ok":true}')
            return
        if self.path == "/metrics":
            with LOCK:
                entries = list(COUNTS.items())
                times = dict(DURATIONS)
                buckets = dict(BUCKET_COUNTS)
            output = ["# HELP demo_requests_total Handled work requests", "# TYPE demo_requests_total counter"]
            for code, count in entries:
                output.append(f'demo_requests_total{{service="{NAME}",code="{code}"}} {count}')
            output += ["# HELP demo_request_seconds_sum Total request latency in seconds", "# TYPE demo_request_seconds_sum counter"]
            for code, val in times.items():
                output.append(f'demo_request_seconds_sum{{service="{NAME}",code="{code}"}} {val:.9f}')
            output += ["# HELP demo_request_duration_seconds End-to-end service processing duration", "# TYPE demo_request_duration_seconds histogram"]
            for bound in BUCKETS:
                output.append(f'demo_request_duration_seconds_bucket{{service="{NAME}",le="{bound}"}} {buckets.get(bound, 0)}')
            output.append(f'demo_request_duration_seconds_bucket{{service="{NAME}",le="+Inf"}} {sum(count for _, count in entries)}')
            output.append(f'demo_request_duration_seconds_sum{{service="{NAME}"}} {sum(times.values()):.9f}')
            output.append(f'demo_request_duration_seconds_count{{service="{NAME}"}} {sum(count for _, count in entries)}')
            output += ["# TYPE process_cpu_seconds_total counter", f"process_cpu_seconds_total {time.process_time():.9f}"]
            output += ["# HELP demo_process_peak_resident_memory_bytes Linux peak resident set size", "# TYPE demo_process_peak_resident_memory_bytes gauge", f"demo_process_peak_resident_memory_bytes {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}"]
            self.response(200, "\n".join(output) + "\n", "text/plain; version=0.0.4")
            return
        if self.path != "/work":
            self.response(404, '{"error":"not found"}')
            return

        begin = time.time_ns()
        start = time.monotonic()
        traceparent = self.headers.get("traceparent", "").split("-")
        valid = len(traceparent) == 4 and len(traceparent[1]) == 32 and len(traceparent[2]) == 16
        trace_id = traceparent[1] if valid else secrets.token_hex(16)
        parent = traceparent[2] if valid else ""
        span_id = secrets.token_hex(8)
        status = 200
        payload = {"service": NAME}
        try:
            if DELAY_MS:
                time.sleep(DELAY_MS / 1000.0)
            if FAULT == "fail":
                raise RuntimeError("controlled synthetic fault")
            if NEXT:
                request = Request(NEXT, headers={"traceparent": f"00-{trace_id}-{span_id}-01"})
                try:
                    with urlopen(request, timeout=3.0) as response:
                        payload["downstream"] = json.loads(response.read())
                except HTTPError as error:
                    status = 502
                    payload["error"] = f"dependency returned HTTP {error.code}"
                except (URLError, TimeoutError, ValueError) as error:
                    status = 502
                    payload["error"] = f"dependency unavailable: {type(error).__name__}"
        except RuntimeError as error:
            status = 503
            payload["error"] = str(error)
        finally:
            elapsed = time.monotonic() - start
            with LOCK:
                COUNTS[str(status)] += 1
                DURATIONS[str(status)] += elapsed
                for bound in BUCKETS:
                    if elapsed <= bound:
                        BUCKET_COUNTS[bound] += 1
            trace_send(trace_id, span_id, parent, begin, time.time_ns(), status)
        self.response(status, json.dumps(payload))


if __name__ == "__main__":
    # Handle SIGTERM explicitly even when Python is PID 1 in a container.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    port = int(os.environ.get("PORT", "8080"))
    print(f"Listening on :{port} as {NAME}; next={NEXT}; delay={DELAY_MS}; fault={FAULT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()

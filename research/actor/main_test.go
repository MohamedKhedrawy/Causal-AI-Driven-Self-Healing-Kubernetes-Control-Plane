package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"
)

func TestSafetyAndIdempotence(t *testing.T) {
	patches := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "PATCH" {
			patches++
		}
		json.NewEncoder(w).Encode(map[string]any{"metadata": map[string]string{"resourceVersion": "1"}, "spec": map[string]any{"template": map[string]any{"metadata": map[string]any{"annotations": map[string]string{"causal.local/decision": "old"}}}}})
	}))
	defer server.Close()
	file, err := os.CreateTemp(t.TempDir(), "token")
	if err != nil {
		t.Fatal(err)
	}
	file.WriteString("test")
	file.Close()
	a := &Actor{client: server.Client(), kubeURL: server.URL, tokenFile: file.Name(), allowed: map[string]bool{"benchmark-store": true}, allowClear: true, dryRun: true, cooldown: time.Minute, counts: map[string]int{}}
	d := Decision{ID: "new", Target: "benchmark-store", Action: "clear_fault", Confidence: .95, CreatedAt: float64(time.Now().Unix())}
	a.handle(d)
	if patches != 0 || a.status["result"] != "dry_run" {
		t.Fatal(a.status, patches)
	}
	a.dryRun = false
	d.Target = "frontend"
	a.handle(d)
	if patches != 0 || a.status["result"] != "rejected" {
		t.Fatal(a.status)
	}
	d.Target = "benchmark-store"
	d.ID = "old"
	a.handle(d)
	if patches != 0 || a.status["result"] != "duplicate" {
		t.Fatal(a.status)
	}
	d.ID = "new"
	d.CreatedAt -= 200
	a.handle(d)
	if patches != 0 {
		t.Fatal("stale proposal was applied")
	}
	d.CreatedAt = float64(time.Now().Unix())
	a.handle(d)
	if patches != 1 || a.status["result"] != "applied" {
		t.Fatal(a.status, patches)
	}
}

func TestHealthyIdlePollClearsStartupError(t *testing.T) {
	code := http.StatusServiceUnavailable
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(code) }))
	defer server.Close()
	a := &Actor{client: server.Client(), brainURL: server.URL, dryRun: true, status: map[string]any{"result": "starting"}, counts: map[string]int{}}
	a.poll()
	if a.status["result"] != "error" {
		t.Fatal(a.status)
	}
	code = http.StatusNoContent
	a.poll()
	if a.status["result"] != "idle" || a.status["brain_connected"] != true || a.status["dry_run"] != true || a.status["error"] != nil {
		t.Fatal(a.status)
	}
	if a.counts["idle"] != 0 {
		t.Fatal("healthy idle polls must not count as decisions")
	}
	a.status["result"] = "applied"
	a.poll()
	if a.status["result"] != "applied" {
		t.Fatal("last action should remain visible", a.status)
	}
}

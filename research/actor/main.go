// Namespace-scoped local remediation controller. No cluster-admin permission.
package main

import (
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

type Decision struct {
	ID         string  `json:"id"`
	Target     string  `json:"target"`
	Action     string  `json:"action"`
	Confidence float64 `json:"confidence"`
	CreatedAt  float64 `json:"created_at"`
}
type Actor struct {
	client                       *http.Client
	kubeURL, tokenFile, brainURL string
	dryRun, allowClear           bool
	allowed                      map[string]bool
	cooldown                     time.Duration
	mu                           sync.Mutex
	status                       map[string]any
	counts                       map[string]int
}

func env(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}
func (a *Actor) report(d Decision, result string, err error) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.status = map[string]any{"id": d.ID, "target": d.Target, "action": d.Action, "result": result, "dry_run": a.dryRun, "time": time.Now().UTC()}
	if err != nil {
		a.status["error"] = err.Error()
	}
	a.counts[result]++
	b, _ := json.Marshal(a.status)
	log.Print(string(b))
}
func (a *Actor) kube(method, target string, body []byte) ([]byte, error) {
	req, err := http.NewRequest(method, a.kubeURL+"/apis/apps/v1/namespaces/demo/deployments/"+target, bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	token, err := os.ReadFile(a.tokenFile)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Authorization", "Bearer "+strings.TrimSpace(string(token)))
	req.Header.Set("Content-Type", "application/strategic-merge-patch+json")
	resp, err := a.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	data, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return nil, err
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("Kubernetes HTTP %d: %.200s", resp.StatusCode, data)
	}
	return data, nil
}
func (a *Actor) handle(d Decision) {
	if d.ID == "" || len(d.ID) > 120 || !a.allowed[d.Target] || d.Confidence < .9 || d.Confidence > 1 || d.CreatedAt <= 0 || time.Since(time.Unix(int64(d.CreatedAt), 0)) > 120*time.Second || d.CreatedAt > float64(time.Now().Unix()+5) {
		a.report(d, "rejected", fmt.Errorf("invalid, stale or unauthorized decision"))
		return
	}
	if d.Action != "restart" && !(d.Action == "clear_fault" && d.Target == "benchmark-store" && a.allowClear) {
		a.report(d, "rejected", fmt.Errorf("action is not enabled"))
		return
	}
	data, err := a.kube("GET", d.Target, nil)
	if err != nil {
		a.report(d, "error", err)
		return
	}
	var deployment struct {
		Metadata struct {
			ResourceVersion string `json:"resourceVersion"`
		} `json:"metadata"`
		Spec struct {
			Template struct {
				Metadata struct {
					Annotations map[string]string `json:"annotations"`
				} `json:"metadata"`
			} `json:"template"`
		} `json:"spec"`
	}
	if err = json.Unmarshal(data, &deployment); err != nil || deployment.Metadata.ResourceVersion == "" {
		a.report(d, "error", fmt.Errorf("invalid deployment response"))
		return
	}
	annotations := deployment.Spec.Template.Metadata.Annotations
	if annotations["causal.local/decision"] == d.ID {
		a.report(d, "duplicate", nil)
		return
	}
	if last, err := time.Parse(time.RFC3339Nano, annotations["causal.local/action-at"]); err == nil && time.Since(last) < a.cooldown {
		a.report(d, "cooldown", nil)
		return
	}
	if a.dryRun {
		a.report(d, "dry_run", nil)
		return
	}
	template := map[string]any{"metadata": map[string]any{"annotations": map[string]string{"causal.local/decision": d.ID, "causal.local/action-at": time.Now().UTC().Format(time.RFC3339Nano)}}}
	if d.Action == "clear_fault" {
		template["spec"] = map[string]any{"containers": []any{map[string]any{"name": "microservice", "env": []any{map[string]string{"name": "FAULT_MODE", "value": "none"}}}}}
	}
	patch, _ := json.Marshal(map[string]any{"metadata": map[string]string{"resourceVersion": deployment.Metadata.ResourceVersion}, "spec": map[string]any{"template": template}})
	_, err = a.kube("PATCH", d.Target, patch)
	if err != nil {
		a.report(d, "error", err)
	} else {
		a.report(d, "applied", nil)
	}
}
func (a *Actor) poll() {
	resp, err := a.client.Get(a.brainURL + "/decision")
	if err != nil {
		a.report(Decision{}, "error", err)
		return
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNoContent {
		a.mu.Lock()
		if a.status["result"] == "error" || a.status["result"] == "starting" {
			a.status = map[string]any{"result": "idle", "dry_run": a.dryRun}
		}
		delete(a.status, "error")
		a.status["last_poll_at"] = time.Now().UTC()
		a.status["brain_connected"] = true
		a.mu.Unlock()
		return
	}
	if resp.StatusCode != 200 {
		a.report(Decision{}, "error", fmt.Errorf("brain HTTP %d", resp.StatusCode))
		return
	}
	var d Decision
	if err = json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&d); err != nil {
		a.report(d, "error", err)
		return
	}
	a.handle(d)
}
func (a *Actor) handlers() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) { fmt.Fprintln(w, "ok") })
	mux.HandleFunc("/status", func(w http.ResponseWriter, r *http.Request) {
		a.mu.Lock()
		defer a.mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(a.status)
	})
	mux.HandleFunc("/metrics", func(w http.ResponseWriter, r *http.Request) {
		a.mu.Lock()
		defer a.mu.Unlock()
		w.Header().Set("Content-Type", "text/plain; version=0.0.4")
		fmt.Fprintln(w, "# TYPE causal_actor_decisions_total counter")
		for result, n := range a.counts {
			fmt.Fprintf(w, "causal_actor_decisions_total{result=%s} %d\n", strconv.Quote(result), n)
		}
	})
	return mux
}
func main() {
	if env("REMEDIATION_NAMESPACE", "demo") != "demo" {
		log.Fatal("only demo namespace is supported")
	}
	dry, err := strconv.ParseBool(env("REMEDIATION_DRY_RUN", "true"))
	if err != nil {
		log.Fatal(err)
	}
	clear, err := strconv.ParseBool(env("ALLOW_BENCHMARK_FAULT_CLEAR", "false"))
	if err != nil {
		log.Fatal(err)
	}
	ca, err := os.ReadFile("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
	if err != nil {
		log.Fatal(err)
	}
	roots := x509.NewCertPool()
	if !roots.AppendCertsFromPEM(ca) {
		log.Fatal("invalid Kubernetes CA")
	}
	cooldown, err := time.ParseDuration(env("COOLDOWN", "60s"))
	if err != nil || cooldown < time.Second {
		log.Fatal("invalid COOLDOWN")
	}
	a := &Actor{client: &http.Client{Timeout: 5 * time.Second, Transport: &http.Transport{TLSClientConfig: &tls.Config{RootCAs: roots, MinVersion: tls.VersionTLS12}}, CheckRedirect: func(r *http.Request, via []*http.Request) error { return http.ErrUseLastResponse }}, kubeURL: "https://kubernetes.default.svc", tokenFile: "/var/run/secrets/kubernetes.io/serviceaccount/token", brainURL: env("CAUSAL_BRAIN_URL", "http://causal-brain:8000"), dryRun: dry, allowClear: clear, allowed: map[string]bool{}, cooldown: cooldown, status: map[string]any{"result": "starting", "dry_run": dry}, counts: map[string]int{}}
	for _, name := range strings.Split(env("ALLOWED_DEPLOYMENTS", "benchmark-store"), ",") {
		if name != "benchmark-store" && name != "benchmark-gateway" {
			log.Fatal("unsupported deployment in allowlist")
		}
		a.allowed[name] = true
	}
	go func() {
		s := &http.Server{Addr: ":8081", Handler: a.handlers(), ReadHeaderTimeout: 5 * time.Second}
		log.Fatal(s.ListenAndServe())
	}()
	log.Printf("local controller started dry_run=%t allow_clear=%t", dry, clear)
	for {
		a.poll()
		time.Sleep(2 * time.Second)
	}
}

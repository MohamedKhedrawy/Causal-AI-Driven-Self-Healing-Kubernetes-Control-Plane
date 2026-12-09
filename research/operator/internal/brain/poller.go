// Package brain connects the operator to the Causal Brain: it reads /causal-decision and emits
// Remediation objects. Safety rules (confirmation, allow-list, interventional evidence, cooldown,
// one action at a time) mirror the ones of the previous actor.
package brain

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"time"

	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"

	causalv1 "causal-lab/operator/api/v1alpha1"
)

var executable = map[string]bool{
	"restart": true, "restart_callers": true, "scale_up": true, "quarantine": true, "isolate_network": true,
}

type decision struct {
	Status      string `json:"status"`
	RootCause   string `json:"root_cause"`
	Confirmed   bool   `json:"confirmed"`
	FaultKind   string `json:"fault_kind"`
	Ranked      bool   `json:"candidate_actions_ranked"`
	Probability []struct {
		Action string    `json:"action"`
		P      float64   `json:"p_recovery"`
		CI     []float64 `json:"ci95"`
		N      int       `json:"n"`
	} `json:"intervention_probability"`
}

// Poller implements manager.Runnable.
type Poller struct {
	Client        client.Client
	URL           string
	Namespace     string // namespace of the Remediation objects
	Allowed       map[string]bool
	Interval      time.Duration
	Cooldown      time.Duration
	MinLower      float64 // minimum lower bound of the 95% CI of P(recovery | do(action))
	DryRun        bool
	AllowUnranked bool // fall back to `restart` when the Brain has no interventional table
	HTTP          *http.Client
}

// Start polls until the context is cancelled.
func (p *Poller) Start(ctx context.Context) error {
	if p.HTTP == nil {
		p.HTTP = &http.Client{Timeout: 5 * time.Second}
	}
	t := time.NewTicker(p.Interval)
	defer t.Stop()
	for {
		select {
		case <-ctx.Done():
			return nil
		case <-t.C:
			if err := p.once(ctx); err != nil {
				log.Printf("poll: %v", err)
			}
		}
	}
}

func (p *Poller) once(ctx context.Context) error {
	resp, err := p.HTTP.Get(p.URL + "/causal-decision")
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("brain returned HTTP %d", resp.StatusCode)
	}
	var d decision
	if err := json.NewDecoder(resp.Body).Decode(&d); err != nil {
		return err
	}
	if d.Status != "decided" || !d.Confirmed || d.RootCause == "" {
		return nil
	}
	if !p.Allowed[d.RootCause] {
		return fmt.Errorf("root cause %q is not in the allow-list", d.RootCause)
	}

	action, reason := "", ""
	for _, c := range d.Probability { // already ranked by the Brain
		if executable[c.Action] && len(c.CI) == 2 && c.CI[0] >= p.MinLower {
			action = c.Action
			reason = fmt.Sprintf("kind=%s P(recovery|do(%s))=%.2f CI95=[%.2f,%.2f] n=%d", d.FaultKind, c.Action, c.P, c.CI[0], c.CI[1], c.N)
			break
		}
	}
	if action == "" && p.AllowUnranked && !d.Ranked {
		action, reason = "restart", "no interventional table available: default restart"
	}
	if action == "" {
		return nil // no action with enough interventional evidence
	}

	var existing causalv1.RemediationList
	if err := p.Client.List(ctx, &existing, client.InNamespace(p.Namespace)); err != nil {
		return err
	}
	for _, e := range existing.Items {
		active := e.Status.Phase == "" || e.Status.Phase == causalv1.PhasePending || e.Status.Phase == causalv1.PhaseRunning
		recent := time.Since(e.CreationTimestamp.Time) < p.Cooldown
		if active || (recent && e.Spec.Target == d.RootCause) {
			return nil // one action at a time, and a cooldown per target
		}
	}

	id := fmt.Sprintf("rem-%s-%d", d.RootCause, time.Now().Unix())
	rem := &causalv1.Remediation{
		ObjectMeta: metav1.ObjectMeta{Name: id, Namespace: p.Namespace},
		Spec: causalv1.RemediationSpec{
			Target: d.RootCause, Action: action, DecisionID: id, DryRun: p.DryRun, Reason: reason,
		},
	}
	if err := p.Client.Create(ctx, rem); err != nil {
		return err
	}
	log.Printf("created %s: %s %s (%s) dryRun=%v", id, action, d.RootCause, reason, p.DryRun)
	return nil
}

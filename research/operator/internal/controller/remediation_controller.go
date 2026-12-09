package controller

import (
	"context"
	"fmt"
	"strings"
	"time"

	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"

	causalv1 "causal-lab/operator/api/v1alpha1"
)

// RemediationReconciler turns Remediation objects (emitted by the Causal Brain) into cluster mutations.
type RemediationReconciler struct {
	client.Client
	TargetNamespace string          // namespace of the workload (Online Boutique: demo)
	Allowed         map[string]bool // Deployments the operator may touch
	DryRun          bool            // enforce dry-run for every resource, including manually created ones
}

// Reconcile executes a Remediation exactly once: Pending -> Running -> Succeeded | Failed | DryRun.
func (r *RemediationReconciler) Reconcile(ctx context.Context, req ctrl.Request) (ctrl.Result, error) {
	var rem causalv1.Remediation
	if err := r.Get(ctx, req.NamespacedName, &rem); err != nil {
		return ctrl.Result{}, client.IgnoreNotFound(err)
	}

	switch rem.Status.Phase {
	case causalv1.PhaseSucceeded, causalv1.PhaseFailed, causalv1.PhaseDryRun:
		return ctrl.Result{}, nil
	case causalv1.PhaseRunning:
		// never re-run an action that may already have been applied
		if rem.Status.StartedAt != nil && time.Since(rem.Status.StartedAt.Time) > 2*time.Minute {
			return ctrl.Result{}, r.finish(ctx, &rem, causalv1.PhaseFailed, "interrupted while running; not retried", nil)
		}
		return ctrl.Result{RequeueAfter: 30 * time.Second}, nil
	}

	if !r.Allowed[rem.Spec.Target] {
		return ctrl.Result{}, r.finish(ctx, &rem, causalv1.PhaseFailed, "target is not in the allow-list", nil)
	}
	if r.DryRun || rem.Spec.DryRun {
		msg := fmt.Sprintf("dry-run: would %s %s", rem.Spec.Action, strings.Join(plan(&rem), ", "))
		return ctrl.Result{}, r.finish(ctx, &rem, causalv1.PhaseDryRun, msg, plan(&rem))
	}

	now := metav1.Now()
	rem.Status.Phase = causalv1.PhaseRunning
	rem.Status.StartedAt = &now
	if err := r.Status().Update(ctx, &rem); err != nil {
		return ctrl.Result{}, err
	}

	affected, err := r.execute(ctx, &rem)
	if err != nil {
		return ctrl.Result{}, r.finish(ctx, &rem, causalv1.PhaseFailed, err.Error(), affected)
	}
	return ctrl.Result{}, r.finish(ctx, &rem, causalv1.PhaseSucceeded, "applied "+rem.Spec.Action, affected)
}

func (r *RemediationReconciler) finish(ctx context.Context, rem *causalv1.Remediation, phase, msg string, affected []string) error {
	now := metav1.Now()
	rem.Status.Phase = phase
	rem.Status.Message = msg
	rem.Status.Affected = affected
	rem.Status.FinishedAt = &now
	return r.Status().Update(ctx, rem)
}

// SetupWithManager registers the controller.
func (r *RemediationReconciler) SetupWithManager(mgr ctrl.Manager) error {
	return ctrl.NewControllerManagedBy(mgr).For(&causalv1.Remediation{}).Complete(r)
}

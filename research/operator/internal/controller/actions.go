package controller

import (
	"context"
	"fmt"
	"sort"
	"time"

	appsv1 "k8s.io/api/apps/v1"
	corev1 "k8s.io/api/core/v1"
	netv1 "k8s.io/api/networking/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"

	causalv1 "causal-lab/operator/api/v1alpha1"
)

// calls is the documented Online Boutique call graph (caller -> callees). It is the same graph the
// experiments used (EDGES in experiments/run_trial.py), so restart_callers behaves exactly as measured.
var calls = map[string][]string{
	"frontend": {"adservice", "cartservice", "checkoutservice", "currencyservice",
		"productcatalogservice", "recommendationservice", "shippingservice"},
	"checkoutservice": {"cartservice", "currencyservice", "emailservice", "paymentservice",
		"productcatalogservice", "shippingservice"},
	"recommendationservice": {"productcatalogservice"},
	"cartservice":           {"redis-cart"},
}

// callersOf returns the direct callers of a service.
func callersOf(svc string) []string {
	var out []string
	for caller, callees := range calls {
		for _, c := range callees {
			if c == svc {
				out = append(out, caller)
				break
			}
		}
	}
	sort.Strings(out)
	return out
}

// plan lists the Deployments an action touches.
func plan(rem *causalv1.Remediation) []string {
	if rem.Spec.Action == "restart_callers" {
		return append([]string{rem.Spec.Target}, callersOf(rem.Spec.Target)...)
	}
	return []string{rem.Spec.Target}
}

// execute performs the action and returns the Deployments it touched.
func (r *RemediationReconciler) execute(ctx context.Context, rem *causalv1.Remediation) ([]string, error) {
	affected := plan(rem)
	for _, name := range affected {
		if !r.Allowed[name] {
			return nil, fmt.Errorf("%s is not in the allow-list", name)
		}
	}
	var err error
	switch rem.Spec.Action {
	case "restart", "restart_callers":
		for _, name := range affected {
			if err = r.restart(ctx, name); err != nil {
				break
			}
		}
	case "scale_up":
		replicas := int32(2)
		if rem.Spec.Replicas != nil {
			replicas = *rem.Spec.Replicas
		}
		err = r.scale(ctx, rem.Spec.Target, replicas)
	case "quarantine":
		err = r.quarantine(ctx, rem.Spec.Target)
	case "isolate_network":
		err = r.isolate(ctx, rem.Spec.Target)
	default:
		err = fmt.Errorf("unknown action %q", rem.Spec.Action)
	}
	return affected, err
}

func (r *RemediationReconciler) deployment(ctx context.Context, name string) (*appsv1.Deployment, error) {
	var d appsv1.Deployment
	if err := r.Get(ctx, client.ObjectKey{Namespace: r.TargetNamespace, Name: name}, &d); err != nil {
		return nil, err
	}
	return &d, nil
}

// restart is `kubectl rollout restart`: it stamps the pod template so the Deployment rolls.
func (r *RemediationReconciler) restart(ctx context.Context, name string) error {
	d, err := r.deployment(ctx, name)
	if err != nil {
		return err
	}
	base := d.DeepCopy()
	if d.Spec.Template.Annotations == nil {
		d.Spec.Template.Annotations = map[string]string{}
	}
	d.Spec.Template.Annotations["kubectl.kubernetes.io/restartedAt"] = time.Now().UTC().Format(time.RFC3339)
	return r.Patch(ctx, d, client.MergeFrom(base))
}

func (r *RemediationReconciler) scale(ctx context.Context, name string, replicas int32) error {
	d, err := r.deployment(ctx, name)
	if err != nil {
		return err
	}
	base := d.DeepCopy()
	d.Spec.Replicas = &replicas
	return r.Patch(ctx, d, client.MergeFrom(base))
}

// quarantine removes the `app` label from the pods: they leave the Service endpoints and the
// ReplicaSet starts replacements (same as `kubectl label pod <p> app-` in the experiments).
func (r *RemediationReconciler) quarantine(ctx context.Context, name string) error {
	var pods corev1.PodList
	if err := r.List(ctx, &pods, client.InNamespace(r.TargetNamespace), client.MatchingLabels{"app": name}); err != nil {
		return err
	}
	for i := range pods.Items {
		pod := &pods.Items[i]
		base := pod.DeepCopy()
		delete(pod.Labels, "app")
		if err := r.Patch(ctx, pod, client.MergeFrom(base)); err != nil {
			return err
		}
	}
	return nil
}

// isolate denies all ingress to the service (network isolation). It was measured as ineffective for
// Classes A-C, so the Brain never ranks it first; it is kept because the PDF requires the capability.
func (r *RemediationReconciler) isolate(ctx context.Context, name string) error {
	np := &netv1.NetworkPolicy{
		ObjectMeta: metav1.ObjectMeta{Name: "isolate-" + name, Namespace: r.TargetNamespace},
		Spec: netv1.NetworkPolicySpec{
			PodSelector: metav1.LabelSelector{MatchLabels: map[string]string{"app": name}},
			PolicyTypes: []netv1.PolicyType{netv1.PolicyTypeIngress},
		},
	}
	if err := r.Create(ctx, np); err != nil && !apierrors.IsAlreadyExists(err) {
		return err
	}
	return nil
}

package controller

import (
	"context"
	"testing"

	causalv1 "causal-lab/operator/api/v1alpha1"
	appsv1 "k8s.io/api/apps/v1"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestRestartCallersHonorsControllerDryRun(t *testing.T) {
	for _, tc := range []struct {
		name  string
		dry   bool
		phase string
	}{
		{"controller dry run covers a manually created active request", true, causalv1.PhaseDryRun},
		{"active restart patches the root and direct callers", false, causalv1.PhaseSucceeded},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx := context.Background()
			scheme := runtime.NewScheme()
			for _, add := range []func(*runtime.Scheme) error{appsv1.AddToScheme, causalv1.AddToScheme} {
				if err := add(scheme); err != nil {
					t.Fatal(err)
				}
			}

			rem := &causalv1.Remediation{
				ObjectMeta: metav1.ObjectMeta{Name: "test-remediation", Namespace: "causal-system"},
				Spec:       causalv1.RemediationSpec{Target: "productcatalogservice", Action: "restart_callers"},
			}
			allowed := map[string]bool{}
			objects := []client.Object{rem}
			names := []string{"productcatalogservice", "checkoutservice", "frontend", "recommendationservice", "redis-cart"}
			for _, name := range names {
				allowed[name] = true
				objects = append(objects, &appsv1.Deployment{ObjectMeta: metav1.ObjectMeta{Name: name, Namespace: "demo"}})
			}
			kube := fake.NewClientBuilder().WithScheme(scheme).WithStatusSubresource(rem).WithObjects(objects...).Build()
			reconciler := &RemediationReconciler{Client: kube, TargetNamespace: "demo", Allowed: allowed, DryRun: tc.dry}
			key := client.ObjectKeyFromObject(rem)
			if _, err := reconciler.Reconcile(ctx, ctrl.Request{NamespacedName: key}); err != nil {
				t.Fatal(err)
			}
			if err := kube.Get(ctx, key, rem); err != nil {
				t.Fatal(err)
			}
			if rem.Status.Phase != tc.phase {
				t.Fatalf("phase = %q, want %q", rem.Status.Phase, tc.phase)
			}
			for _, name := range names {
				var d appsv1.Deployment
				if err := kube.Get(ctx, client.ObjectKey{Name: name, Namespace: "demo"}, &d); err != nil {
					t.Fatal(err)
				}
				restarted := d.Spec.Template.Annotations["kubectl.kubernetes.io/restartedAt"] != ""
				if want := !tc.dry && name != "redis-cart"; restarted != want {
					t.Errorf("%s: restarted = %t, want %t", name, restarted, want)
				}
			}
		})
	}
}

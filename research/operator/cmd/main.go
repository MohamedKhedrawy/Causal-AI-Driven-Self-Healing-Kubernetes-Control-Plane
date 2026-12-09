// Command main is the Causal Actor: a Kubebuilder (controller-runtime) operator that executes the
// remediations decided by the Causal Brain on the Online Boutique deployments.
package main

import (
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"

	"k8s.io/apimachinery/pkg/runtime"
	utilruntime "k8s.io/apimachinery/pkg/util/runtime"
	clientgoscheme "k8s.io/client-go/kubernetes/scheme"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	"sigs.k8s.io/controller-runtime/pkg/healthz"
	"sigs.k8s.io/controller-runtime/pkg/log/zap"
	metricsserver "sigs.k8s.io/controller-runtime/pkg/metrics/server"

	causalv1 "causal-lab/operator/api/v1alpha1"
	"causal-lab/operator/internal/brain"
	"causal-lab/operator/internal/controller"
)

var scheme = runtime.NewScheme()

func init() {
	utilruntime.Must(clientgoscheme.AddToScheme(scheme))
	utilruntime.Must(causalv1.AddToScheme(scheme))
}

func env(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

func main() {
	ctrl.SetLogger(zap.New())
	ownNS := env("POD_NAMESPACE", "causal-system")
	targetNS := env("TARGET_NAMESPACE", "demo")
	allowed := map[string]bool{}
	for _, s := range strings.Split(env("ALLOWED_TARGETS",
		"adservice,cartservice,checkoutservice,currencyservice,emailservice,frontend,paymentservice,"+
			"productcatalogservice,recommendationservice,redis-cart,shippingservice"), ",") {
		allowed[strings.TrimSpace(s)] = true
	}
	minLower, _ := strconv.ParseFloat(env("MIN_LOWER_BOUND", "0.5"), 64)
	interval, _ := time.ParseDuration(env("POLL_INTERVAL", "5s"))
	cooldown, _ := time.ParseDuration(env("COOLDOWN", "300s"))
	dryRun := env("DRY_RUN", "true") != "false"

	mgr, err := ctrl.NewManager(ctrl.GetConfigOrDie(), ctrl.Options{
		Scheme:                 scheme,
		Metrics:                metricsserver.Options{BindAddress: env("METRICS_ADDR", ":8080")},
		HealthProbeBindAddress: env("PROBE_ADDR", ":8081"),
		// namespace-scoped: no cluster-wide list/watch, no cluster-admin
		Cache: cache.Options{DefaultNamespaces: map[string]cache.Config{ownNS: {}, targetNS: {}}},
	})
	must(err)

	must((&controller.RemediationReconciler{
		Client: mgr.GetClient(), TargetNamespace: targetNS, Allowed: allowed, DryRun: dryRun,
	}).SetupWithManager(mgr))

	must(mgr.Add(&brain.Poller{
		Client: mgr.GetClient(), URL: env("BRAIN_URL", "http://causal-brain.causal-system:8000"),
		Namespace: ownNS, Allowed: allowed, Interval: interval, Cooldown: cooldown, MinLower: minLower,
		DryRun:        dryRun,
		AllowUnranked: env("ALLOW_UNRANKED", "false") == "true",
	}))

	must(mgr.AddHealthzCheck("healthz", healthz.Ping))
	must(mgr.AddReadyzCheck("readyz", healthz.Ping))
	must(mgr.Start(ctrl.SetupSignalHandler()))
}

func must(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, "fatal:", err)
		os.Exit(1)
	}
}

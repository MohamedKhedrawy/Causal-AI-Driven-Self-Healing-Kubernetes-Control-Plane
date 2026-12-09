package v1alpha1

import metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"

// Phases of a Remediation.
const (
	PhasePending   = "Pending"
	PhaseRunning   = "Running"
	PhaseSucceeded = "Succeeded"
	PhaseFailed    = "Failed"
	PhaseDryRun    = "DryRun"
)

// RemediationSpec is the declarative payload emitted by the Causal Brain.
type RemediationSpec struct {
	// Target is the Deployment diagnosed as the root cause.
	// +kubebuilder:validation:MinLength=1
	Target string `json:"target"`

	// Action is the intervention to execute.
	// +kubebuilder:validation:Enum=restart;restart_callers;scale_up;quarantine;isolate_network
	Action string `json:"action"`

	// DecisionID identifies the Brain decision (used for idempotency and audit).
	// +optional
	DecisionID string `json:"decisionId,omitempty"`

	// DryRun records what would be done without touching the workload.
	// +optional
	DryRun bool `json:"dryRun,omitempty"`

	// Replicas is used by scale_up (default 2, the value used in the experiments).
	// +optional
	Replicas *int32 `json:"replicas,omitempty"`

	// Reason is the Brain's justification: fault kind and the counterfactual estimate P(recovery | do(action)).
	// +optional
	Reason string `json:"reason,omitempty"`
}

// RemediationStatus is the observed state.
type RemediationStatus struct {
	// +optional
	Phase string `json:"phase,omitempty"`
	// +optional
	Message string `json:"message,omitempty"`
	// Affected lists the Deployments the action touched (or would touch in dry-run).
	// +optional
	Affected []string `json:"affected,omitempty"`
	// +optional
	StartedAt *metav1.Time `json:"startedAt,omitempty"`
	// +optional
	FinishedAt *metav1.Time `json:"finishedAt,omitempty"`
}

// +kubebuilder:object:root=true
// +kubebuilder:subresource:status
// +kubebuilder:printcolumn:name="Target",type=string,JSONPath=`.spec.target`
// +kubebuilder:printcolumn:name="Action",type=string,JSONPath=`.spec.action`
// +kubebuilder:printcolumn:name="Phase",type=string,JSONPath=`.status.phase`
// +kubebuilder:printcolumn:name="DryRun",type=boolean,JSONPath=`.spec.dryRun`

// Remediation is the Schema for the remediations API.
type Remediation struct {
	metav1.TypeMeta   `json:",inline"`
	metav1.ObjectMeta `json:"metadata,omitempty"`

	Spec   RemediationSpec   `json:"spec,omitempty"`
	Status RemediationStatus `json:"status,omitempty"`
}

// +kubebuilder:object:root=true

// RemediationList contains a list of Remediation.
type RemediationList struct {
	metav1.TypeMeta `json:",inline"`
	metav1.ListMeta `json:"metadata,omitempty"`
	Items           []Remediation `json:"items"`
}

func init() {
	SchemeBuilder.Register(&Remediation{}, &RemediationList{})
}

variable "region" {
  description = "Emulated AWS region"
  type        = string
  default     = "us-east-1"
}

variable "project" {
  type    = string
  default = "causal-lab"
}

variable "cluster_name" {
  type    = string
  default = "causal-lab"
}

variable "node_count" {
  description = "Number of LocalStack Docker-backed EKS workers; start with 1 on laptops"
  type        = number
  default     = 1
  validation {
    condition     = var.node_count >= 1 && var.node_count <= 3 && floor(var.node_count) == var.node_count
    error_message = "node_count must be an integer from 1 to 3"
  }
}

variable "node_instance_type" {
  description = "AWS instance-type API metadata. NOT a physical limit on local Docker resources."
  type        = string
  default     = "t3.medium"
}

variable "manage_node_group" {
  description = "Create a LocalStack-managed node group only with its embedded k3s provider. Existing-cluster mode manages physical workers with the persistent K3d runtime."
  type        = bool
  default     = false
}

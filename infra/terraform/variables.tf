variable "cluster_name" {
  description = "Name of the kind cluster."
  type        = string
  default     = "prodguard"
}

variable "node_image" {
  description = "kindest/node image (Kubernetes version)."
  type        = string
  default     = "kindest/node:v1.34.0"
}

variable "worker_count" {
  description = "Number of worker nodes. Use 1 on low-RAM machines."
  type        = number
  default     = 2
}

variable "http_host_port" {
  description = "Host port mapped to ingress HTTP."
  type        = number
  default     = 8088
}

variable "https_host_port" {
  description = "Host port mapped to ingress HTTPS."
  type        = number
  default     = 8443
}

variable "namespaces" {
  description = "Namespaces created at bootstrap."
  type        = list(string)
  default     = ["apps", "data", "monitoring", "argocd"]
}

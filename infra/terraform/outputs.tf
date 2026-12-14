output "cluster_name" {
  value = kind_cluster.this.name
}

output "kubeconfig_context" {
  value = "kind-${kind_cluster.this.name}"
}

output "ingress_url" {
  value = "http://localhost:${var.http_host_port}"
}

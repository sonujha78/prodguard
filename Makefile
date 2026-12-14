.PHONY: cluster-up cluster-down compose-up compose-down

cluster-up:
	cd infra/terraform && terraform init && terraform apply -auto-approve

cluster-down:
	cd infra/terraform && terraform destroy -auto-approve

compose-up:
	docker compose up -d --build

compose-down:
	docker compose down

.PHONY: cluster-up cluster-down compose-up compose-down

cluster-up:
	cd infra/terraform && terraform init && terraform apply -auto-approve

cluster-down:
	cd infra/terraform && terraform destroy -auto-approve

compose-up:
	docker compose up -d --build

compose-down:
	docker compose down

sealed-secrets:
	kubectl apply -f https://github.com/bitnami/sealed-secrets/releases/download/v0.40.0/controller.yaml

argocd:
	kubectl apply --server-side --force-conflicts -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.6/manifests/install.yaml

argocd-tune:
	kubectl patch cm argocd-cmd-params-cm -n argocd --type merge -p '{"data":{"controller.repo.server.timeout.seconds":"180"}}'
	kubectl set env deploy/argocd-repo-server -n argocd ARGOCD_EXEC_TIMEOUT=150s
	kubectl rollout restart statefulset/argocd-application-controller -n argocd

dev-preflight:
	./scripts/dev.sh preflight

dev-forward:
	./scripts/dev.sh forward

dev-status:
	./scripts/dev.sh status

.PHONY: chaos-stop load-test validate

incident-%:
	./scripts/incident.sh $*

chaos-stop:
	kubectl delete -f platform/chaos/experiments/ --ignore-not-found

load-test:
	./scripts/loadtest.sh

validate:
	./scripts/validate.sh

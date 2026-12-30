.PHONY: install-api install-web dev-api dev-web test-api test-integration lint-api build-web eval

install-api:
	cd apps/api && python -m pip install -e ".[dev]"

install-web:
	cd apps/web && npm install

dev-api:
	cd apps/api && uvicorn leados.main:app --reload --port 8000

dev-web:
	cd apps/web && npm run dev

test-api:
	cd apps/api && pytest -q

test-integration:
	cd apps/api && pytest tests/integration -q

lint-api:
	cd apps/api && ruff check src tests

build-web:
	cd apps/web && npm run build

eval:
	cd apps/api && python -m leados.evaluation.cli compare \
		--dataset ../../eval/datasets/leads_v1.jsonl \
		--baseline ../../eval/configs/variant_a_groq_v1.yaml \
		--candidate ../../eval/configs/variant_b_groq_v2.yaml \
		--out-dir ../../eval/reports

PYTHONPATH = PYTHONPATH=./
RUN = $(PYTHONPATH) poetry run
TEST = $(RUN) pytest $(arg)
POETRY_RUN = poetry run

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

.PHONY: install
install: ## Install dependencies
	poetry install --no-interaction --no-ansi --no-root --all-extras

.PHONY: format
format: ## Run linters in format mode
	$(POETRY_RUN) black ./bot_service ./common ./scrapper_service
	$(POETRY_RUN) ruff check --fix ./bot_service ./common ./scrapper_service
	$(POETRY_RUN) mypy --explicit-package-bases ./bot_service ./common ./scrapper_service
	PYTHONPATH=./ $(POETRY_RUN)  pytest --dead-fixtures --dup-fixtures

.PHONY: lint
lint: ## Run linters in check mode
	$(POETRY_RUN) black --check ./bot_service ./common ./scrapper_service
	$(POETRY_RUN) ruff check ./bot_service ./common ./scrapper_service
	$(POETRY_RUN) mypy --explicit-package-bases ./bot_service ./common ./scrapper_service
	PYTHONPATH=./ $(POETRY_RUN) pytest --dead-fixtures --dup-fixtures

.PHONY: test
test: ## Runs pytest with coverage
	$(TEST) tests/ --cov=src --cov-report json --cov-report term --cov-report xml:cobertura.xml

.PHONY: sync
sync:
	git push --progress --porcelain task-1 refs/heads/master:master -f
	git push --progress --porcelain task-2 refs/heads/master:master -f
	git push --progress --porcelain task-3 refs/heads/master:master -f
	git push --progress --porcelain task-4 refs/heads/master:master -f
	git push --progress --porcelain task-5 refs/heads/master:master -f

.PHONY: down
down:
	docker compose down


.PHONY: build
build:
	docker compose up --build


.PHONY: remove
remove:
	docker compose down -v --remove-orphans

.PHONY: mypy
mypy:
	$(POETRY_RUN) mypy --explicit-package-bases ./bot_service ./common ./scrapper_service

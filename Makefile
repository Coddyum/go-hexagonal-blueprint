# Makefile — <PROJECT_NAME>
# Agents are autonomous in dev: they may run every target here except up-prod (block-prod hook).
# Adapt DATABASE_URL / migration paths to the project.

MIGRATE       ?= migrate
SQLC          ?= sqlc
MIGRATIONS    ?= sql/migrations
DB_URL_DEV    ?= $(DATABASE_URL)
DB_URL_PROD   ?= $(DATABASE_URL_PROD)

GUARD_TESTS   := scripts/sommaire_test.sh scripts/block-prod_test.sh scripts/block-env_test.sh \
                 scripts/block-search-scope_test.sh scripts/hook-autocommit_test.sh

.PHONY: help setup run build check verify verify-final lint guards test vet sqlc up-dev up-prod down-dev \
        new-migration schema

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

## --- Setup ---

setup: ## Once per clone: git hooks (pre-push runs make verify) + executable scripts
	git config core.hooksPath .githooks
	chmod +x scripts/*.sh scripts/*.py .githooks/* .codex/hooks/*.sh

## --- Dev ---

run: ## Run the API
	go run ./cmd/api

build: ## Compile everything
	go build ./...

## --- Quality (run before declaring a task done: .claude/rules/validation-before-done.md) ---

verify: ## Every check, one at a time, stops at the first failure
	@echo "→ gofmt";      files="$$(git ls-files --cached --others --exclude-standard '*.go')"; \
		out="$$([ -z "$$files" ] || gofmt -l $$files)"; \
		[ -z "$$out" ] || { echo "$$out"; echo "gofmt: format these files (gofmt -w)"; exit 1; }
	@echo "→ build";      go build ./...
	@echo "→ vet";        go vet ./...
	@echo "→ imports";    ./scripts/check-cross-feature-imports.sh
	@echo "→ sommaires";  ./scripts/check-sommaire.sh
	@echo "→ size";       ./scripts/check-file-size.sh
	@echo "→ migrations"; ./scripts/check-migration-numbers.sh
	@echo "→ tests";      go test ./...
	@echo "→ race";       go test -race ./...
	@echo "verify: OK"

verify-final: verify lint ## make verify, then make lint — before handing a branch over

check: vet test ## vet + tests (quick)

vet: ## go vet
	go vet ./...

test: ## Tests
	go test ./...

lint: guards ## golangci-lint + structural guards + the guards' own tests
	golangci-lint run ./...
	./scripts/check-cross-feature-imports.sh
	./scripts/check-file-size.sh
	./scripts/check-sommaire.sh
	./scripts/check-migration-numbers.sh

guards: ## The table tests of every hook and guard
	@for t in $(GUARD_TESTS); do bash "$$t" || exit 1; done

## --- Database (agents may run these, except up-prod) ---

sqlc: ## Generate internal/database/ from sql/queries/
	$(SQLC) generate

up-dev: ## Apply migrations in dev
	$(MIGRATE) -path $(MIGRATIONS) -database "$(DB_URL_DEV)" up

up-prod: ## Apply migrations in PRODUCTION — human only (block-prod hook)
	$(MIGRATE) -path $(MIGRATIONS) -database "$(DB_URL_PROD)" up

down-dev: ## Roll back 1 migration in dev
	$(MIGRATE) -path $(MIGRATIONS) -database "$(DB_URL_DEV)" down 1

new-migration: ## make new-migration name=create_users
	$(MIGRATE) create -ext sql -dir $(MIGRATIONS) -seq $(name)

schema: ## Regenerate sql/schema/ snapshot from the dev database (adapt to your tooling)
	@echo "Adapt this target to dump the dev schema into sql/schema/ (pg_dump --schema-only of the server's major version)"

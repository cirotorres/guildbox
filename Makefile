LOCAL_COMPOSE := docker compose --env-file docker/.env -f docker/docker-compose.yml
PROD_COMPOSE := docker compose --env-file docker/.env.prod -f docker/docker-compose-prod.yml

.PHONY: help local-init local-up local-down local-restart local-ps local-logs \
	local-seed-scheduling-demo local-seed-barbershop-knowledge-demo \
	local-index-structured-knowledge-demo local-debug-agent-message local-eval-router \
	prod-init prod-up prod-down prod-restart \
	prod-ps prod-logs

help:
	@echo "GuildBox — avaliação portátil (MODE=docker por padrão; MODE=offline para Linux nativo)"
	@echo "  make init / prepare / install / up / down / status / health / logs"
	@echo "  make test-fast / test / test-integration / test-frontend"
	@echo "  make smoke / eval / eval-fake / eval-tools (ARGS= para filtros)"
	@echo "  make seed EMAIL=... / make index EMAIL=... / make debug EMAIL=... MESSAGE=..."
	@echo "  Consulte README.md e docs/OFFLINE.md para preparação e requisitos."
	@echo "  Ambiente histórico (local-*):"
	@echo "  make local-init  cria arquivos locais ausentes sem sobrescrever segredos"
	@echo "  make local-up    sobe aplicação e infraestrutura local"
	@echo "  make local-down  para o ambiente local sem apagar volumes"
	@echo "  make local-restart  reinicia o ambiente local preservando volumes"
	@echo "  make local-ps    mostra os serviços locais"
	@echo "  make local-logs  acompanha API e worker locais"
	@echo "  make local-seed-scheduling-demo  repõe a agenda demo de ciro@ciro.com"
	@echo "  make local-seed-barbershop-knowledge-demo  repõe barbearia demo e agenda básica"
	@echo "  make local-index-structured-knowledge-demo  indexa FAQ/regras/produtos/serviços"
	@echo "  make local-debug-agent-message MESSAGE='texto'  depura planner, fontes e prompt"
	@echo "  make local-eval-router  avalia o planner do roteador (router_cases.json, provider real)"
	@echo "  make local-eval-router ARGS='--json --check'  JSON e código 1 fora da meta"
	@echo "  make prod-init   cria modelos de configuração de produção"
	@echo "  make prod-up     sobe aplicação usando serviços externos"
	@echo "  make prod-down   para a aplicação de produção sem apagar volumes"
	@echo "  make prod-restart  reinicia a aplicação de produção sem apagar volumes"
	@echo "  make prod-ps     mostra os serviços de produção"
	@echo "  make prod-logs   acompanha API e worker de produção"

local-init:
	@test -f backend/.env || { cp backend/.env.example backend/.env; echo "Criado backend/.env; preencha os segredos."; }
	@test -f docker/.env || { cp docker/.env.example docker/.env; echo "Criado docker/.env."; }

local-up: local-init
	@docker start guildbox-pg-dev >/dev/null 2>&1 || { echo "Container guildbox-pg-dev não encontrado."; exit 1; }
	@for attempt in $$(seq 1 30); do \
		docker exec guildbox-pg-dev pg_isready -U guildbox -d guildbox >/dev/null 2>&1 && break; \
		test $$attempt -lt 30 || { echo "PostgreSQL guildbox-pg-dev não ficou pronto."; exit 1; }; \
		sleep 1; \
	done
	$(LOCAL_COMPOSE) up -d --build --remove-orphans

local-down:
	$(LOCAL_COMPOSE) down

local-restart: local-down local-up

local-ps:
	$(LOCAL_COMPOSE) ps -a

local-logs:
	$(LOCAL_COMPOSE) logs -f api worker frontend

local-seed-scheduling-demo:
	$(LOCAL_COMPOSE) exec -T -e PYTHONPATH=/app api \
		python /app/scripts/seed_scheduling_demo.py --email ciro@ciro.com

local-seed-barbershop-knowledge-demo:
	$(LOCAL_COMPOSE) exec -T -e PYTHONPATH=/app api \
		python /app/scripts/seed_barbershop_knowledge_demo.py --email ciro@ciro.com

local-index-structured-knowledge-demo:
	$(LOCAL_COMPOSE) exec -T -e PYTHONPATH=/app api \
		python /app/scripts/index_structured_knowledge.py --email ciro@ciro.com $(ARGS)

local-debug-agent-message:
	@test -n "$(MESSAGE)" || { \
		echo "Uso: make local-debug-agent-message MESSAGE='texto'"; exit 1; \
	}
	$(LOCAL_COMPOSE) exec -T -e PYTHONPATH=/app api \
		python /app/scripts/debug_agent_message.py \
			--email ciro@ciro.com \
			--message "$(MESSAGE)"

local-eval-router:
	$(LOCAL_COMPOSE) exec -T -e PYTHONPATH=/app api \
		python /app/scripts/evaluate_router.py $(ARGS)

prod-init:
	@test -f backend/.env.production || { cp backend/.env.example backend/.env.production; echo "Criado backend/.env.production; configure Neon, Upstash, Ollama Cloud e demais segredos."; }
	@test -f docker/.env.prod || { cp docker/.env.prod.example docker/.env.prod; echo "Criado docker/.env.prod."; }

prod-up:
	@test -f backend/.env.production || { echo "Falta backend/.env.production. Execute: make prod-init"; exit 1; }
	@test -f docker/.env.prod || { echo "Falta docker/.env.prod. Execute: make prod-init"; exit 1; }
	$(PROD_COMPOSE) up -d --build

prod-down:
	$(PROD_COMPOSE) down

prod-restart: prod-down prod-up

prod-ps:
	$(PROD_COMPOSE) ps -a

prod-logs:
	$(PROD_COMPOSE) logs -f api worker frontend

# Portable evaluation entry points (separate from the historical local/prod stacks).
include scripts/offline/Makefile.eval

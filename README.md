# Digital Twin — démarrage POC

Assistant personnel / double numérique : vision détaillée dans [README Projet Assistant.md](README%20Projet%20Assistant.md).

## Documentation

- [docs/FEATURES.md](docs/FEATURES.md) — fonctionnalités taguées **POV** / **Plus tard**
- [docs/DOCUMENTATION.md](docs/DOCUMENTATION.md) — index de la documentation technique

## Prérequis

- [Docker](https://docs.docker.com/get-docker/) et Docker Compose **v2.20+** (mot-clé `include` dans `docker-compose.yml`)

## Lancer la stack (Docker)

Deux fichiers Compose :

| Fichier | Usage |
|---------|--------|
| [`docker-compose.prod.yml`](docker-compose.prod.yml) | **Production** : nginx (port **8081**), API sans `--reload`, `restart: unless-stopped`. |
| [`docker-compose.dev.yml`](docker-compose.dev.yml) | **Développement** : API **`--reload`** (montage `backend/app`, `backend/alembic`), UI **Vite** (port **5173**, HMR). Volume Postgres séparé (`pgdata_dev`). |

À la racine du dépôt :

```bash
cp .env.example .env
# Éditer .env si vous souhaitez renseigner OPENAI_API_KEY
```

**Production** — `docker compose up` charge la prod via [`docker-compose.yml`](docker-compose.yml) (`include`, Docker Compose **v2.20+**) :

```bash
docker compose up --build
# équivalent explicite :
docker compose -f docker-compose.prod.yml up --build
```

**Développement** (reload + Vite) :

```bash
docker compose -f docker-compose.dev.yml up --build
```

- Santé : [http://localhost:8000/health](http://localhost:8000/health)
- Version : [http://localhost:8000/version](http://localhost:8000/version)
- Swagger : [http://localhost:8000/docs](http://localhost:8000/docs)
- Chat (POST) : `http://localhost:8000/v1/chat` — corps JSON `{"message":"Bonjour"}` ; optionnel `conversation_id` (UUID). La réponse inclut `conversation_id`.
- **Prod** — interface web : [http://localhost:8081](http://localhost:8081) (nginx).
- **Dev** — interface web : [http://localhost:5173](http://localhost:5173) (Vite ; `VITE_API_BASE_URL` par défaut `http://localhost:8000` côté navigateur).

Sans clé API, le chat répond en **mode stub**. Avec `OPENAI_API_KEY`, les appels passent par l’endpoint **compatible OpenAI** (`OPENAI_BASE_URL` / `OPENAI_MODEL`).

En **production**, le build frontend utilise l’argument `VITE_API_BASE_URL` (`.env` racine avant `docker compose build`). En **dev** Docker, `VITE_API_BASE_URL` est injectée au **runtime** dans le service `web`.

### Docker et MCP

- L’image API inclut **Node.js** (pour `npx` / serveurs MCP stdio). Au premier démarrage, si `/app/mcp.servers.json` est absent, l’entrypoint copie un fichier **vide** (`{"mcpServers":{}}`) depuis l’image.
- Pour activer des serveurs : `cp mcp.servers.json.example mcp.servers.json`, renseigner `.env` (`MCP_ENABLED=true`, secrets), puis **décommenter** le volume `./mcp.servers.json:/app/mcp.servers.json:ro` dans [`docker-compose.dev.yml`](docker-compose.dev.yml) ou [`docker-compose.prod.yml`](docker-compose.prod.yml) afin de monter votre fichier (évite d’embarquer des secrets dans l’image).
- `MCP_CONFIG_PATH` par défaut : `/app/mcp.servers.json` dans les fichiers Compose.

### OAuth2 Gmail (multi-utilisateur)

- Variables `GOOGLE_OAUTH_*`, `OAUTH_REDIRECT_BASE_URL`, `OAUTH_TOKEN_ENCRYPTION_KEY`, `OAUTH_STATE_SECRET`, `OAUTH_FRONTEND_SUCCESS_URL` — voir [`.env.example`](.env.example).
- Déclarer dans Google Cloud Console la **redirect URI** : `{OAUTH_REDIRECT_BASE_URL}/v1/integrations/google/callback` (URL atteignable par le navigateur, ex. `http://localhost:8000/...`).
- Page UI : [http://localhost:5173/integrations](http://localhost:5173/integrations) (dev) ou [http://localhost:8081/integrations](http://localhost:8081/integrations) (prod Docker) pour connecter Gmail ; le chat envoie automatiquement l’en-tête `X-User-Id` (UUID stocké dans le navigateur) pour charger les outils Gmail de cet utilisateur.

Arrêt : `docker compose down` (ajoutez `-v` pour supprimer les volumes : `pgdata` en prod, `pgdata_dev` en dev).

Au démarrage du conteneur `api`, **Alembic** applique automatiquement les migrations (`alembic upgrade head`). Hors Docker, depuis `backend/` avec `DATABASE_URL` exportée :

```bash
alembic upgrade head
```

## Tests backend

Avec PostgreSQL joignable (par ex. `docker compose up -d db` puis variable d’environnement) :

```bash
cd backend
pip install -r requirements.txt
export DATABASE_URL=postgresql+asyncpg://digitaltwin:digitaltwin@127.0.0.1:5432/digitaltwin
alembic upgrade head
pytest -v
```

Les tests marqués `integration` nécessitent `DATABASE_URL` ou `TEST_DATABASE_URL` en `postgresql+asyncpg://…`. Sans base, seuls les tests sans persistance s’exécutent.

Sous Docker (réseau Compose, Postgres sur le service `db`) :

```bash
docker compose run --rm -e DATABASE_URL=postgresql+asyncpg://digitaltwin:digitaltwin@db:5432/digitaltwin api pytest -v
```

## Développement local (sans Docker)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows : .venv\Scripts\activate
pip install -r requirements.txt
# Exporter DATABASE_URL (ex. Postgres local) pour persister le chat et obtenir {"db":"ok"} sur /health
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Arborescence utile

- `backend/` — API FastAPI
- `frontend/` — UI React (Vite), premiers écrans branchés sur l’API
- `docs/` — features, index documentation
- `packages/` — emplacements réservés (RAG, mémoire, MCP)

## Frontend (développement local)

Avec l’API déjà joignable sur le port 8000 :

```bash
cd frontend
cp .env.example .env
# Ajuster VITE_API_BASE_URL dans .env si besoin
npm install
npm run dev
```

Ouvrir [http://localhost:5173](http://localhost:5173). Les origines CORS par défaut incluent `http://localhost:5173` et `http://localhost:8081`.

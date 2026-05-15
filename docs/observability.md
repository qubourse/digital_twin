# Observabilité — Better Stack + OpenTelemetry

Ce guide explique comment connecter l’API Digital Twin à [Better Stack](https://betterstack.com) pour centraliser **logs structurés** et **traces distribuées**.

## Architecture

```
API (FastAPI)  --OTLP gRPC-->  otel-collector  --HTTPS-->  Better Stack
```

- L’API exporte traces et logs en OTLP vers le collector Docker (`otel-collector:4317`).
- Le collector ajoute le token Better Stack et relaie vers l’endpoint d’ingestion OTLP.
- Les logs JSON sur stderr restent disponibles via `docker compose logs api` (développement local).

## Prérequis

- Un compte Better Stack avec accès à **Telemetry** (Logs & traces).
- Docker Compose (fichiers `docker-compose.dev.yml` ou `docker-compose.prod.yml`).

## 1. Créer une source OpenTelemetry dans Better Stack

1. Connectez-vous à [telemetry.betterstack.com](https://telemetry.betterstack.com).
2. Créez une nouvelle source de type **OpenTelemetry** (Logs & traces).
3. Notez les deux valeurs affichées :
   - **Source token** (`BETTERSTACK_SOURCE_TOKEN`)
   - **Ingesting host** (`BETTERSTACK_INGESTING_HOST`), par ex. `in.logs.betterstack.com`

Better Stack propose aussi de télécharger une configuration collector pré-remplie ; ce projet utilise le fichier [`otel-collector/config.yaml`](../otel-collector/config.yaml) adapté à Digital Twin.

## 2. Configurer l’environnement

Copiez `.env.example` en `.env` à la racine du dépôt, puis renseignez :

```env
# Activer l’export OTLP depuis l’API
OTEL_ENABLED=true
OTEL_SERVICE_NAME=digitaltwin-api
APP_ENV=development

# Collector (défaut Docker Compose)
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
OTEL_TRACES_SAMPLER=parentbased_always_on
OTEL_TRACES_SAMPLER_ARG=1.0

# Token Better Stack — utilisé par le collector uniquement
BETTERSTACK_SOURCE_TOKEN=votre_token_ici
BETTERSTACK_INGESTING_HOST=in.logs.betterstack.com
```

**Important :** ne commitez jamais le token. En production, injectez-le via les secrets de votre plateforme (Vault, variables CI chiffrées, etc.).

## 3. Démarrer la stack

```bash
docker compose -f docker-compose.dev.yml up --build
```

Services concernés :

| Service | Rôle |
|---------|------|
| `api` | API FastAPI instrumentée |
| `otel-collector` | Relais OTLP → Better Stack |

Sans `OTEL_ENABLED=true`, l’API fonctionne normalement mais n’envoie pas de télémétrie (comportement par défaut en dev).

## 4. Vérifier l’ingestion

1. Ouvrez **Better Stack → Logs & traces → Live tail**.
2. Envoyez une requête de test :

```bash
curl -s -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Bonjour"}'
```

3. Vous devriez voir :
   - Des **logs JSON** avec champs `message`, `service`, `env`, et souvent `trace_id` / `span_id`.
   - Une **trace** nommée `POST /v1/chat` avec des spans enfants : `chat.handle`, `knowledge.search`, `memory.search`, `llm.complete`, requêtes SQLAlchemy, etc.

## 5. Corréler logs et traces

1. Copiez le `trace_id` d’un log JSON (champ hexadécimal sur 32 caractères).
2. Dans Better Stack, filtrez les traces ou logs avec ce `trace_id`.
3. Explorez la waterfall : durée LLM, recherche vectorielle, requêtes base.

Événements de log principaux :

| Événement | Description |
|-----------|-------------|
| `chat.request` / `chat.response` | Cycle complet d’un message chat |
| `llm.request` / `llm.response` | Appel au fournisseur LLM (ou stub) |
| `knowledge.search` / `memory.search` | RAG et mémoire long terme |
| `knowledge.ingest` | Import de connaissances |
| `memory.create` / `memory.update` / `memory.delete` | CRUD mémoire |
| `app.startup` / `app.shutdown` | Cycle de vie de l’API |

## 6. Production

Recommandations :

| Paramètre | Dev | Prod |
|-----------|-----|------|
| `OTEL_ENABLED` | `true` si test Better Stack | `true` |
| `APP_ENV` | `development` | `production` |
| `OTEL_TRACES_SAMPLER` | `parentbased_always_on` | `parentbased_traceidratio` |
| `OTEL_TRACES_SAMPLER_ARG` | `1.0` (100 %) | `0.1` (10 %) ou moins selon le volume |
| `LOG_LEVEL` | `DEBUG` | `INFO` |

Utilisez `docker-compose.prod.yml` et des secrets pour `BETTERSTACK_SOURCE_TOKEN`.

## 7. Dépannage

### Aucune donnée dans Better Stack

```bash
docker compose -f docker-compose.dev.yml logs otel-collector
docker compose -f docker-compose.dev.yml logs api
```

Vérifiez :

- `OTEL_ENABLED=true` sur le service `api`.
- `BETTERSTACK_SOURCE_TOKEN` et `BETTERSTACK_INGESTING_HOST` définis pour `otel-collector`.
- Le collector démarre sans erreur de configuration.

### Erreurs d’export côté API

Si le collector est arrêté alors que `OTEL_ENABLED=true`, des erreurs d’export peuvent apparaître dans les logs API. Soit démarrez le collector, soit désactivez `OTEL_ENABLED` en local.

### Logs locaux sans Better Stack

Laissez `OTEL_ENABLED=false`. Les logs JSON sont toujours émis sur stderr :

```bash
docker compose -f docker-compose.dev.yml logs -f api
```

## 8. Références

- [Better Stack — OpenTelemetry](https://betterstack.com/docs/logs/open-telemetry)
- [Better Stack — Distributed tracing](https://betterstack.com/docs/logs/tracing/intro)
- Configuration collector : [`otel-collector/config.yaml`](../otel-collector/config.yaml)
- Code : [`backend/app/core/telemetry.py`](../backend/app/core/telemetry.py), [`backend/app/core/logging_config.py`](../backend/app/core/logging_config.py)

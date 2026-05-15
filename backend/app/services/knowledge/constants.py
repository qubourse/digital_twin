"""Dimensions d'embedding alignées sur la colonne PostgreSQL vector(N) et les migrations Alembic."""

EMBEDDING_DIMENSIONS = 1536

# Taille max des lots pour l'API OpenAI embeddings (entrées par requête).
EMBEDDING_INPUT_BATCH_SIZE = 64

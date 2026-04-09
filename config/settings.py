from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-20250514"

    # PubMed
    ncbi_api_key: str = ""
    pubmed_max_results: int = 20

    # ClinicalTrials.gov
    clinicaltrials_max_results: int = 50

    # openFDA
    openfda_api_key: str = ""

    # SerpAPI (Google Patents)
    serpapi_key: str = ""

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"

    # ChromaDB
    chroma_persist_dir: str = "data/chroma_db"

    # Cache
    cache_dir: str = "data/cache"

    # Local knowledge base (SQLite) for targets
    target_kb_path: str = "data/kb/targets.db"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    llm_provider: str = "anthropic"
    llm_model: str = ""
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""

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

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def active_llm_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        if self.llm_provider == "anthropic":
            return self.claude_model
        return self.openai_model


settings = Settings()

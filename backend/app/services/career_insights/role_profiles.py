"""
Canonical Career Role Competency Profiles & Matching Helpers
Phase 7 | Feature 48: AI Career Insights & Personalized Career Recommendations
"""

from typing import Any, Dict, List


SUPPORTED_CAREER_ROLES: List[str] = [
    "AI Engineer",
    "Machine Learning Engineer",
    "Data Scientist",
    "Data Analyst",
    "NLP Engineer",
    "Generative AI Engineer",
    "Python Developer",
    "AI Application Developer",
]


ROLE_PROFILES: Dict[str, Dict[str, Any]] = {
    "AI Engineer": {
        "core_skills": ["python", "pytorch", "tensorflow", "langchain", "fastapi", "docker", "rest api", "sql"],
        "secondary_skills": ["llm", "rag", "hugging face", "scikit-learn", "git", "postgresql", "kubernetes", "redis"],
        "required_experience": "0-2+ years (or strong applied AI portfolio with production APIs)",
        "recommended_projects": [
            "End-to-end RAG Knowledge Assistant with FastAPI, vector search, and evaluation harness",
            "Multi-step AI Agent Pipeline with structured tool-calling and fallback handling",
        ],
        "learning_path": [
            "Master Python async backend patterns and FastAPI service design",
            "Build LLM/RAG pipelines using LangChain and local/open-weights models",
            "Containerize AI services with Docker and add automated evaluation tests",
        ],
        "keywords": ["ai engineer", "artificial intelligence", "llm", "agent", "rag", "langchain"],
    },
    "Machine Learning Engineer": {
        "core_skills": ["python", "scikit-learn", "pytorch", "tensorflow", "pandas", "numpy", "sql", "docker"],
        "secondary_skills": ["mlflow", "feature engineering", "statistics", "fastapi", "aws", "kubernetes", "git"],
        "required_experience": "1-3 years in ML modeling, training pipelines, or MLOps",
        "recommended_projects": [
            "Reproducible ML Training & Evaluation Pipeline with experiment tracking and model registry",
            "Real-time Inference Microservice with drift monitoring and batch/online scoring",
        ],
        "learning_path": [
            "Strengthen supervised/unsupervised modeling and feature engineering",
            "Practice PyTorch training loops, hyperparameter tuning, and error analysis",
            "Learn model serving, CI/CD for ML, and containerization",
        ],
        "keywords": ["machine learning", "ml engineer", "mlops", "pytorch", "tensorflow", "scikit-learn"],
    },
    "Data Scientist": {
        "core_skills": ["python", "sql", "pandas", "numpy", "scikit-learn", "statistics", "data visualization"],
        "secondary_skills": ["jupyter", "matplotlib", "seaborn", "a/b testing", "xgboost", "pytorch", "r"],
        "required_experience": "0-2+ years in statistical analysis, experimentation, and predictive modeling",
        "recommended_projects": [
            "Customer Churn Prediction & Uplift Modeling Notebook with business impact analysis",
            "A/B Testing & Statistical Experimentation Framework on real-world event datasets",
        ],
        "learning_path": [
            "Deepen probability, hypothesis testing, and experimental design",
            "Build end-to-end tabular ML models with feature importance and calibration",
            "Communicate insights via clear storytelling dashboards and executive summaries",
        ],
        "keywords": ["data scientist", "data science", "statistics", "experimentation", "modeling"],
    },
    "Data Analyst": {
        "core_skills": ["sql", "python", "excel", "pandas", "data visualization", "tableau", "power bi"],
        "secondary_skills": ["statistics", "postgresql", "etl", "reporting", "numpy", "jupyter"],
        "required_experience": "0-1+ years (entry-level friendly with strong SQL & BI portfolio)",
        "recommended_projects": [
            "Interactive KPI & Funnel Analytics Dashboard backed by normalized PostgreSQL queries",
            "Automated Cohort & Retention Analysis Pipeline with clean executive reporting",
        ],
        "learning_path": [
            "Master complex SQL (window functions, CTEs, query optimization)",
            "Build interactive dashboards in Tableau/Power BI or Python visualization libraries",
            "Practice translating business questions into measurable KPIs",
        ],
        "keywords": ["data analyst", "analytics", "business intelligence", "bi", "sql", "tableau", "power bi"],
    },
    "NLP Engineer": {
        "core_skills": ["python", "pytorch", "hugging face", "nlp", "transformers", "spacy", "langchain"],
        "secondary_skills": ["bert", "tokenization", "rag", "fastapi", "scikit-learn", "docker", "evaluation"],
        "required_experience": "1-2+ years in text processing, transformers, or information retrieval",
        "recommended_projects": [
            "Domain-Specific Named Entity Recognition & Document Classification Pipeline",
            "Hybrid Semantic + BM25 Search & Reranking Engine for Technical Documents",
        ],
        "learning_path": [
            "Master tokenization, embeddings, and Transformer fine-tuning with Hugging Face",
            "Implement information retrieval, chunking, and semantic similarity benchmarks",
            "Deploy low-latency NLP inference endpoints with proper evaluation metrics",
        ],
        "keywords": ["nlp", "natural language", "transformers", "hugging face", "spacy", "text"],
    },
    "Generative AI Engineer": {
        "core_skills": ["python", "langchain", "llm", "rag", "prompt engineering", "fastapi", "vector database"],
        "secondary_skills": ["ollama", "hugging face", "pytorch", "react", "docker", "structured output", "pydantic"],
        "required_experience": "0-2+ years building LLM applications, RAG systems, or agent workflows",
        "recommended_projects": [
            "Multi-Agent Workflow Orchestrator with Pydantic schema validation and guardrails",
            "Local-First Private Document Copilot using Ollama, LangChain, and semantic indexing",
        ],
        "learning_path": [
            "Master structured prompting, Pydantic output validation, and failure recovery",
            "Build hybrid RAG pipelines with chunking, metadata filtering, and evals",
            "Optimize latency, caching, and streaming UX for AI applications",
        ],
        "keywords": ["generative ai", "genai", "llm", "rag", "prompt", "langchain", "ollama"],
    },
    "Python Developer": {
        "core_skills": ["python", "fastapi", "sql", "postgresql", "rest api", "git", "pytest", "docker"],
        "secondary_skills": ["django", "flask", "sqlalchemy", "redis", "celery", "linux", "ci/cd"],
        "required_experience": "0-2+ years in backend web services, APIs, and automated testing",
        "recommended_projects": [
            "Production-grade REST API with FastAPI, SQLAlchemy, Alembic migrations, and pytest suite",
            "Asynchronous Background Job & Notification Worker with Redis/Celery",
        ],
        "learning_path": [
            "Strengthen Python typing, async I/O, and clean service-repository architecture",
            "Master relational database modeling, indexing, and SQLAlchemy/Alembic",
            "Write comprehensive unit/integration tests with pytest and containerize with Docker",
        ],
        "keywords": ["python developer", "backend", "fastapi", "django", "flask", "software engineer"],
    },
    "AI Application Developer": {
        "core_skills": ["python", "react", "javascript", "fastapi", "rest api", "langchain", "sql", "git"],
        "secondary_skills": ["typescript", "tailwind css", "ollama", "docker", "postgresql", "llm", "html", "css"],
        "required_experience": "0-2+ years in full-stack web apps integrated with AI capabilities",
        "recommended_projects": [
            "Full-Stack AI Career/Productivity SaaS with React, FastAPI, and local LLM integration",
            "Streaming AI Assistant UI with session persistence, error recovery, and analytics",
        ],
        "learning_path": [
            "Pair modern React/Tailwind frontend patterns with clean REST API contracts",
            "Integrate structured LLM workflows with caching, timeouts, and deterministic fallbacks",
            "Add end-to-end user isolation, validation, and automated frontend/backend tests",
        ],
        "keywords": ["ai application", "full stack", "fullstack", "react", "fastapi", "copilot"],
    },
}


def get_role_profile(role_name: str) -> Dict[str, Any]:
    """Return canonical profile for a supported role, or synthesize a clean profile for custom roles."""
    cleaned = (role_name or "").strip()
    for known, profile in ROLE_PROFILES.items():
        if known.lower() == cleaned.lower():
            return {"role": known, **profile}

    lower = cleaned.lower()
    if any(k in lower for k in ("genai", "generative", "llm")):
        base = ROLE_PROFILES["Generative AI Engineer"]
    elif any(k in lower for k in ("nlp", "language")):
        base = ROLE_PROFILES["NLP Engineer"]
    elif any(k in lower for k in ("ml", "machine learning")):
        base = ROLE_PROFILES["Machine Learning Engineer"]
    elif any(k in lower for k in ("scientist", "research")):
        base = ROLE_PROFILES["Data Scientist"]
    elif any(k in lower for k in ("analyst", "bi", "analytics")):
        base = ROLE_PROFILES["Data Analyst"]
    elif any(k in lower for k in ("full", "app", "frontend", "react")):
        base = ROLE_PROFILES["AI Application Developer"]
    elif "python" in lower or "backend" in lower:
        base = ROLE_PROFILES["Python Developer"]
    else:
        base = ROLE_PROFILES["AI Engineer"]

    return {
        "role": cleaned or "AI Engineer",
        "core_skills": list(base["core_skills"]),
        "secondary_skills": list(base["secondary_skills"]),
        "required_experience": base["required_experience"],
        "recommended_projects": list(base["recommended_projects"]),
        "learning_path": list(base["learning_path"]),
        "keywords": [lower] if lower else list(base["keywords"]),
    }

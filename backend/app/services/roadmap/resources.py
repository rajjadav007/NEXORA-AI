"""
Verified Learning Resources Registry
Phase 7 | Feature 41: Curated, real, verified official docs, tutorials, practice platforms,
and project ideas. Never fabricates unverified URLs.
"""

from typing import Any, Dict, List
from app.schemas.roadmap import LearningResourceSchema
from app.services.job_matching.service import _canonicalize_skill


_VERIFIED_RESOURCES: Dict[str, Dict[str, Any]] = {
    "python": {
        "official_docs": ("Python 3 Official Documentation", "https://docs.python.org/3/"),
        "tutorial": ("The Python Tutorial", "https://docs.python.org/3/tutorial/"),
        "practice_platform": ("Exercism Python Track", "https://exercism.org/tracks/python"),
        "project_ideas": ["Build an async CLI data pipeline with pytest unit tests and typed config."],
    },
    "fastapi": {
        "official_docs": ("FastAPI Official Documentation", "https://fastapi.tiangolo.com/"),
        "tutorial": ("FastAPI User Guide & Tutorial", "https://fastapi.tiangolo.com/tutorial/"),
        "practice_platform": ("TestDriven.io FastAPI Guides", "https://testdriven.io/guides/"),
        "project_ideas": ["Create a CRUD REST API with Pydantic v2 validation, SQLAlchemy, and pytest."],
    },
    "django": {
        "official_docs": ("Django Official Documentation", "https://docs.djangoproject.com/"),
        "tutorial": ("Writing Your First Django App", "https://docs.djangoproject.com/en/stable/intro/tutorial01/"),
        "practice_platform": ("Django Girls Tutorial", "https://tutorial.djangogirls.org/"),
        "project_ideas": ["Build an authenticated task-tracking web app using Django ORM and DRF."],
    },
    "flask": {
        "official_docs": ("Flask Official Documentation", "https://flask.palletsprojects.com/"),
        "tutorial": ("Flask Quickstart Guide", "https://flask.palletsprojects.com/en/stable/quickstart/"),
        "practice_platform": ("Exercism Python Track", "https://exercism.org/tracks/python"),
        "project_ideas": ["Build a lightweight REST microservice with Flask blueprints and pytest."],
    },
    "javascript": {
        "official_docs": ("MDN JavaScript Reference", "https://developer.mozilla.org/en-US/docs/Web/JavaScript"),
        "tutorial": ("JavaScript.info Modern Tutorial", "https://javascript.info/"),
        "practice_platform": ("Exercism JavaScript Track", "https://exercism.org/tracks/javascript"),
        "project_ideas": ["Build an async API dashboard using Fetch API and state caching."],
    },
    "typescript": {
        "official_docs": ("TypeScript Official Documentation", "https://www.typescriptlang.org/docs/"),
        "tutorial": ("TypeScript Handbook", "https://www.typescriptlang.org/docs/handbook/intro.html"),
        "practice_platform": ("TypeScript Playground", "https://www.typescriptlang.org/play"),
        "project_ideas": ["Refactor a JavaScript client SDK with strict TypeScript generics and discriminated unions."],
    },
    "react": {
        "official_docs": ("React Official Documentation", "https://react.dev/"),
        "tutorial": ("Learn React Interactive Guide", "https://react.dev/learn"),
        "practice_platform": ("Frontend Mentor Challenges", "https://www.frontendmentor.io/"),
        "project_ideas": ["Build a filterable analytics dashboard with custom hooks and accessible UI."],
    },
    "next.js": {
        "official_docs": ("Next.js Official Documentation", "https://nextjs.org/docs"),
        "tutorial": ("Next.js App Router Learn Course", "https://nextjs.org/learn"),
        "practice_platform": ("Vercel Templates & Examples", "https://vercel.com/templates/next.js"),
        "project_ideas": ["Create an SSR/ISR portfolio & job tracker app with server actions."],
    },
    "node.js": {
        "official_docs": ("Node.js Official Documentation", "https://nodejs.org/en/docs"),
        "tutorial": ("Node.js Learn Guide", "https://nodejs.org/en/learn/getting-started/introduction-to-nodejs"),
        "practice_platform": ("Exercism JavaScript Track", "https://exercism.org/tracks/javascript"),
        "project_ideas": ["Build a streaming file processor and REST service using native Node test runner."],
    },
    "postgresql": {
        "official_docs": ("PostgreSQL Official Documentation", "https://www.postgresql.org/docs/"),
        "tutorial": ("PostgreSQL Tutorial", "https://www.postgresqltutorial.com/"),
        "practice_platform": ("PostgreSQL Exercises (PGExercises)", "https://pgexercises.com/"),
        "project_ideas": ["Design a normalized relational schema with composite indexes and EXPLAIN ANALYZE tuning."],
    },
    "mysql": {
        "official_docs": ("MySQL Official Documentation", "https://dev.mysql.com/doc/"),
        "tutorial": ("MySQL Getting Started Tutorial", "https://dev.mysql.com/doc/mysql-getting-started/en/"),
        "practice_platform": ("SQLBolt Interactive Lessons", "https://sqlbolt.com/"),
        "project_ideas": ["Model an order & inventory database with transactions and query indexing."],
    },
    "sql": {
        "official_docs": ("PostgreSQL SQL Reference", "https://www.postgresql.org/docs/current/sql.html"),
        "tutorial": ("SQLBolt Interactive SQL Tutorial", "https://sqlbolt.com/"),
        "practice_platform": ("LeetCode SQL 50", "https://leetcode.com/studyplan/top-sql-50/"),
        "project_ideas": ["Write analytical CTE and window-function reports over sample business datasets."],
    },
    "mongodb": {
        "official_docs": ("MongoDB Official Manual", "https://www.mongodb.com/docs/manual/"),
        "tutorial": ("MongoDB University Free Courses", "https://learn.mongodb.com/"),
        "practice_platform": ("MongoDB Atlas Free Sandbox", "https://www.mongodb.com/atlas"),
        "project_ideas": ["Build an aggregation-pipeline analytics API backed by MongoDB indexes."],
    },
    "redis": {
        "official_docs": ("Redis Official Documentation", "https://redis.io/docs/latest/"),
        "tutorial": ("Redis University", "https://redis.io/learn/"),
        "practice_platform": ("Try Redis Interactive", "https://redis.io/try-free/"),
        "project_ideas": ["Implement rate limiting and cache-aside API acceleration with Redis TTLs."],
    },
    "docker": {
        "official_docs": ("Docker Official Documentation", "https://docs.docker.com/"),
        "tutorial": ("Docker Getting Started Workshop", "https://docs.docker.com/get-started/"),
        "practice_platform": ("Play with Docker", "https://labs.play-with-docker.com/"),
        "project_ideas": ["Containerize a FastAPI + PostgreSQL + React stack with multi-stage Dockerfiles and Compose."],
    },
    "kubernetes": {
        "official_docs": ("Kubernetes Official Documentation", "https://kubernetes.io/docs/home/"),
        "tutorial": ("Kubernetes Basics Tutorial", "https://kubernetes.io/docs/tutorials/kubernetes-basics/"),
        "practice_platform": ("Killercoda Kubernetes Scenarios", "https://killercoda.com/areas/kubernetes"),
        "project_ideas": ["Deploy a multi-replica web service locally with Deployments, Services, and readiness probes."],
    },
    "terraform": {
        "official_docs": ("Terraform Official Documentation", "https://developer.hashicorp.com/terraform/docs"),
        "tutorial": ("HashiCorp Terraform Tutorials", "https://developer.hashicorp.com/terraform/tutorials"),
        "practice_platform": ("HashiCorp Developer Sandboxes", "https://developer.hashicorp.com/terraform/tutorials/docker-get-started"),
        "project_ideas": ["Provision reproducible local Docker or cloud networking infrastructure using Terraform modules."],
    },
    "aws": {
        "official_docs": ("AWS Official Documentation", "https://docs.aws.amazon.com/"),
        "tutorial": ("AWS Skill Builder Free Training", "https://skillbuilder.aws/"),
        "practice_platform": ("AWS Hands-On Tutorials", "https://aws.amazon.com/getting-started/hands-on/"),
        "project_ideas": ["Design a serverless API architecture diagram and IAM least-privilege policy set."],
    },
    "git": {
        "official_docs": ("Git Official Reference", "https://git-scm.com/doc"),
        "tutorial": ("Pro Git Book (Free)", "https://git-scm.com/book/en/v2"),
        "practice_platform": ("Learn Git Branching", "https://learngitbranching.js.org/"),
        "project_ideas": ["Practice interactive rebase, bisect, and clean feature-branch PR workflows."],
    },
    "linux": {
        "official_docs": ("Linux Kernel & Man Pages", "https://man7.org/linux/man-pages/"),
        "tutorial": ("Linux Journey", "https://linuxjourney.com/"),
        "practice_platform": ("OverTheWire Bandit Wargame", "https://overthewire.org/wargames/bandit/"),
        "project_ideas": ["Automate service health monitoring and log rotation with shell scripts and systemd."],
    },
    "langchain": {
        "official_docs": ("LangChain Python Documentation", "https://python.langchain.com/docs/introduction/"),
        "tutorial": ("LangChain Tutorials", "https://python.langchain.com/docs/tutorials/"),
        "practice_platform": ("LangChain Academy", "https://academy.langchain.com/"),
        "project_ideas": ["Build a structured-output local Ollama assistant using ChatPromptTemplate and Pydantic."],
    },
    "pytorch": {
        "official_docs": ("PyTorch Official Documentation", "https://pytorch.org/docs/stable/index.html"),
        "tutorial": ("PyTorch Official Tutorials", "https://pytorch.org/tutorials/"),
        "practice_platform": ("Kaggle Learn & Notebooks", "https://www.kaggle.com/learn"),
        "project_ideas": ["Train and evaluate a clean modular PyTorch classifier with reproducible seeds."],
    },
    "machine learning": {
        "official_docs": ("Scikit-learn Documentation", "https://scikit-learn.org/stable/user_guide.html"),
        "tutorial": ("Google Machine Learning Crash Course", "https://developers.google.com/machine-learning/crash-course"),
        "practice_platform": ("Kaggle Competitions & Learn", "https://www.kaggle.com/learn"),
        "project_ideas": ["Build an end-to-end tabular ML pipeline with cross-validation and error analysis."],
    },
    "scikit-learn": {
        "official_docs": ("Scikit-learn Official Docs", "https://scikit-learn.org/stable/"),
        "tutorial": ("Scikit-learn Getting Started", "https://scikit-learn.org/stable/getting_started.html"),
        "practice_platform": ("Kaggle Learn Intro to ML", "https://www.kaggle.com/learn/intro-to-machine-learning"),
        "project_ideas": ["Create a feature-engineered classification pipeline with ColumnTransformer and ROC-AUC metrics."],
    },
    "pandas": {
        "official_docs": ("Pandas Official Documentation", "https://pandas.pydata.org/docs/"),
        "tutorial": ("Pandas 10 Minutes & User Guide", "https://pandas.pydata.org/docs/user_guide/10min.html"),
        "practice_platform": ("Kaggle Pandas Course", "https://www.kaggle.com/learn/pandas"),
        "project_ideas": ["Clean, aggregate, and profile a messy public CSV dataset into summary reports."],
    },
    "graphql": {
        "official_docs": ("GraphQL Official Specification & Docs", "https://graphql.org/learn/"),
        "tutorial": ("How to GraphQL", "https://www.howtographql.com/"),
        "practice_platform": ("GraphQL Playground / Apollo Sandbox", "https://studio.apollographql.com/sandbox/explorer"),
        "project_ideas": ["Implement a typed GraphQL schema with DataLoader batching to eliminate N+1 queries."],
    },
    "tailwind css": {
        "official_docs": ("Tailwind CSS Official Docs", "https://tailwindcss.com/docs"),
        "tutorial": ("Tailwind CSS Core Concepts", "https://tailwindcss.com/docs/utility-first"),
        "practice_platform": ("Tailwind Play Sandbox", "https://play.tailwindcss.com/"),
        "project_ideas": ["Build a responsive multi-breakpoint dashboard layout with accessible dark/light contrast."],
    },
    "figma": {
        "official_docs": ("Figma Learn & Help Center", "https://help.figma.com/hc/en-us"),
        "tutorial": ("Figma Design Basics", "https://help.figma.com/hc/en-us/sections/4405269443991-Figma-for-beginners"),
        "practice_platform": ("Figma Community UI Kits", "https://www.figma.com/community"),
        "project_ideas": ["Design a component library using Auto Layout, variables, and interactive prototype flows."],
    },
    "java": {
        "official_docs": ("Oracle Java Documentation", "https://docs.oracle.com/en/java/"),
        "tutorial": ("Dev.java Official Tutorials", "https://dev.java/learn/"),
        "practice_platform": ("Exercism Java Track", "https://exercism.org/tracks/java"),
        "project_ideas": ["Build a concurrent task scheduler with JUnit 5 tests."],
    },
    "go": {
        "official_docs": ("Go Official Documentation", "https://go.dev/doc/"),
        "tutorial": ("A Tour of Go", "https://go.dev/tour/welcome/1"),
        "practice_platform": ("Exercism Go Track", "https://exercism.org/tracks/go"),
        "project_ideas": ["Write a concurrent HTTP worker pool in Go with table-driven unit tests."],
    },
    "rust": {
        "official_docs": ("The Rust Programming Language Book", "https://doc.rust-lang.org/book/"),
        "tutorial": ("Rust by Example", "https://doc.rust-lang.org/rust-by-example/"),
        "practice_platform": ("Exercism Rust Track", "https://exercism.org/tracks/rust"),
        "project_ideas": ["Build a fast CLI text/JSON analyzer using serde and cargo test."],
    },
    "communication": {
        "official_docs": ("Google Technical Writing Courses", "https://developers.google.com/tech-writing"),
        "tutorial": ("Atlassian Team Playbook", "https://www.atlassian.com/team-playbook"),
        "practice_platform": ("Pramp Peer Interview Practice", "https://www.pramp.com/"),
        "project_ideas": ["Write a concise architecture RFC and present a 5-minute walkthrough of a technical project."],
    },
    "stakeholder management": {
        "official_docs": ("Atlassian Team Playbook - Stakeholder Alignment", "https://www.atlassian.com/team-playbook/plays/stakeholder-communications-plan"),
        "tutorial": ("Product School Stakeholder Guides", "https://productschool.com/blog"),
        "practice_platform": ("Atlassian Playbook Templates", "https://www.atlassian.com/team-playbook"),
        "project_ideas": ["Draft a project status & risk-mitigation brief tailored to engineering and business leads."],
    },
    "leadership": {
        "official_docs": ("Atlassian Team Playbook", "https://www.atlassian.com/team-playbook"),
        "tutorial": ("Google re:Work Manager Guides", "https://rework.withgoogle.com/"),
        "practice_platform": ("Exercism Mentoring", "https://exercism.org/docs/mentoring"),
        "project_ideas": ["Lead a sprint retrospective or mentor a peer through a documented code review checklist."],
    },
}


def get_verified_resources_for_skill(skill_name: str, skill_bucket: str = "Technical Skill") -> Dict[str, Any]:
    """
    Return verified official documentation, tutorial, practice platform, and project ideas.
    Never generates unverified or fake URLs.
    """
    canon_key, _ = _canonicalize_skill(skill_name)
    entry = _VERIFIED_RESOURCES.get(canon_key) or _VERIFIED_RESOURCES.get(skill_name.strip().lower())

    if entry:
        doc_title, doc_url = entry["official_docs"]
        tut_title, tut_url = entry["tutorial"]
        prac_title, prac_url = entry["practice_platform"]
        resources: List[LearningResourceSchema] = [
            LearningResourceSchema(title=doc_title, url=doc_url, resource_type="official_docs"),
            LearningResourceSchema(title=tut_title, url=tut_url, resource_type="tutorial"),
            LearningResourceSchema(title=prac_title, url=prac_url, resource_type="practice_platform"),
        ]
        return {
            "primary_url": doc_url,
            "resources": resources,
            "project_ideas": list(entry.get("project_ideas") or []),
        }

    # Safe verified general portals when specific skill has no custom entry
    if skill_bucket == "Soft Skill":
        resources = [
            LearningResourceSchema(
                title="Google Technical Writing & Communication",
                url="https://developers.google.com/tech-writing",
                resource_type="official_docs",
            ),
            LearningResourceSchema(
                title="Atlassian Team Playbook",
                url="https://www.atlassian.com/team-playbook",
                resource_type="tutorial",
            ),
        ]
        project_ideas = [f"Document and present a STAR case study demonstrating {skill_name} in delivery."]
        primary_url = "https://www.atlassian.com/team-playbook"
    else:
        resources = [
            LearningResourceSchema(
                title="developer.roadmap.sh Career & Skill Guides",
                url="https://roadmap.sh/",
                resource_type="tutorial",
            ),
            LearningResourceSchema(
                title="freeCodeCamp Curriculum",
                url="https://www.freecodecamp.org/learn/",
                resource_type="practice_platform",
            ),
        ]
        project_ideas = [f"Build and test a focused sample repository demonstrating {skill_name} fundamentals."]
        primary_url = "https://roadmap.sh/"

    return {
        "primary_url": primary_url,
        "resources": resources,
        "project_ideas": project_ideas,
    }

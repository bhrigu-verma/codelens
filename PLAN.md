# CodeLens — Intelligent Codebase Intelligence Platform

> **Production-grade AI platform** that deeply understands codebases — not just syntax, but architecture, patterns, dependencies, technical debt, security vulnerabilities, and migration paths. Built for engineering teams that take code quality seriously.

---

## 🎯 Product Vision

CodeLens is the **GitHub Copilot for understanding and transforming existing code**, not writing new code. The insight is that most developer time is spent *reading and modifying* existing code, not writing from scratch — and no tool does this well today.

### Target Users
1. **Engineering Managers** — Need visibility into tech debt, code quality trends, team productivity
2. **Senior Engineers** — Onboarding to new codebases, architecture analysis, migration planning
3. **Security Teams** — Automated vulnerability detection, dependency auditing
4. **Platform Teams** — Large-scale migrations (Py2→3, React class→hooks, REST→GraphQL)
5. **Open Source Maintainers** — Understanding PRs, enforcing patterns, generating documentation

### Revenue Model
- **Starter:** Free — 3 repos, 50 AI queries/month
- **Pro (₹999/mo / $12/mo):** 20 repos, 2000 queries, migration engine
- **Team (₹4999/mo / $60/mo):** Unlimited repos, GitHub App integration, team analytics
- **Enterprise:** Self-hosted, SSO, audit logs, custom models

---

## 🚀 Feature List (20+ Features)

### Core Analysis Engine
1. **Multi-language AST Parsing** — 12 languages: Python, JavaScript, TypeScript, Go, Java, Kotlin, Rust, Ruby, PHP, C, C++, Swift. Real tree-sitter parsing — not regex hacks.
2. **Dependency Graph Visualization** — Interactive D3.js graph showing function calls, class inheritance, import chains. Find circular dependencies instantly.
3. **Code Quality Metrics Dashboard** — Cyclomatic complexity, cognitive complexity, Halstead metrics, coupling, cohesion, maintainability index — per file, per module, over time.
4. **Technical Debt Scanner** — Detects god classes, long methods, feature envy, shotgun surgery, dead code, duplicate code blocks (with diff threshold), magic numbers.
5. **Security Vulnerability Detection** — SQL injection patterns, hardcoded secrets, insecure deserialization, path traversal, XSS vectors, outdated dependency CVEs via OSV database.
6. **Incremental Analysis** — Git-diff-aware re-analysis. Only re-parse changed files. Full repo analysis cached.

### AI Q&A & Search
7. **Semantic Code Search** — "Find all places we handle payment errors" — hybrid vector + BM25 + graph expansion. Returns exact lines with context.
8. **Codebase Chatbot** — Multi-turn conversation about your codebase. "How does authentication work?" → "Where are the edge cases?" → "What changed in last month?" Chat history preserved per repo.
9. **Function Explainer** — Click any function → instant AI explanation with: what it does, inputs/outputs, side effects, callers/callees, potential issues, suggested improvements.
10. **Architecture Overview Generator** — Auto-generate architectural documentation from code: component diagrams, data flow diagrams, API surface summaries. Export as Markdown or PDF.
11. **Onboarding Assistant** — "I'm new to this codebase, give me a guided tour" → AI generates a structured onboarding document: key concepts, important files, entry points, gotchas.

### Migration Engine
12. **Automated Code Migration** — Deterministic + AI-hybrid migrations:
    - Python 2 → 3 (100+ rule coverage)
    - React Class Components → Hooks
    - JavaScript → TypeScript (type inference)
    - CommonJS → ESM
    - Sync → Async/Await
    - Express.js → Fastify
    - REST API → GraphQL schema generation
13. **Migration Plan Generator** — Before touching code, generates a prioritized migration plan: complexity scores per file, estimated effort, risk assessment, suggested order, breaking change warnings.
14. **Test Generation** — Post-migration, AI generates unit tests for migrated functions (pytest, jest, go test). Increase test coverage automatically.
15. **Migration Diff Viewer** — Side-by-side before/after with syntax highlighting, per-line explanation of every change, one-click rollback.

### Code Review & PR Intelligence
16. **AI PR Reviewer** — Paste a git diff or connect GitHub App. AI reviews: logic errors, missing tests, performance regressions, security issues, style guide violations. Configurable severity levels.
17. **Commit Message Generator** — Given a diff, generates a semantic commit message following Conventional Commits spec.
18. **Change Impact Analysis** — "If I change this function, what else breaks?" — traces all callers, generates impact report with affected test files.

### Monitoring & Analytics
19. **Code Quality Trends** — Charts: complexity over time, tech debt growth/reduction, test coverage trends, PR review turnaround. Exportable as CSV/PNG.
20. **Hot Files Report** — Which files are modified most often? Which have the highest complexity + most changes? These are your biggest refactoring targets.
21. **Team Contribution Analytics** — Per-developer: lines added/removed, complexity introduced, test coverage added, code review participation (GitHub App).
22. **Scheduled Re-analysis** — Daily/weekly automated repo re-analysis with email/Slack digest of quality delta.

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLIENT LAYER                            │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────────┐  │
│  │  Next.js 14  │  │  GitHub App  │  │  REST API (public)  │  │
│  │  Dashboard   │  │  (webhook)   │  │  (3rd party clients)│  │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬──────────┘  │
└─────────┼────────────────┼──────────────────────┼──────────────┘
          │                │                      │
          ▼                ▼                      ▼
┌─────────────────────────────────────────────────────────────────┐
│              FastAPI Gateway (apps/api)                         │
│  JWT Auth · RBAC · Rate Limiting · Audit Logging               │
│  REST endpoints + SSE streams + WebSocket                       │
└──────────────────────────┬──────────────────────────────────────┘
                           │
          ┌────────────────┼──────────────────────────┐
          ▼                ▼                          ▼
┌──────────────┐  ┌──────────────────┐  ┌────────────────────┐
│  Ingestion   │  │  Query / Chat    │  │  Migration Engine  │
│  Service     │  │  Service         │  │  Service           │
│  ──────────  │  │  ──────────────  │  │  ────────────────  │
│ tree-sitter  │  │ Hybrid RAG       │  │ Rule Engine +      │
│ AST parsing  │  │ Vector+BM25+     │  │ LLM Transforms     │
│ Git clone    │  │ Graph expansion  │  │ Diff Generation    │
│ Neo4j build  │  │ Reranking        │  │ Test Generation    │
└──────┬───────┘  └──────┬───────────┘  └────────┬───────────┘
       │                 │                        │
       ▼                 ▼                        ▼
┌─────────────────────────────────────────────────────────────────┐
│              Celery Workers (Redis broker)                      │
│  Queue: ingestion · analysis · migration · monitoring           │
└──────────────────────────┬──────────────────────────────────────┘
                           │
          ┌────────────────┼──────────────────────────┐
          ▼                ▼                          ▼
┌──────────────┐  ┌──────────────────┐  ┌────────────────────┐
│  PostgreSQL  │  │  Qdrant          │  │  Neo4j             │
│  (metadata)  │  │  (embeddings)    │  │  (code graph)      │
└──────────────┘  └──────────────────┘  └────────────────────┘
          ▲                ▲                          ▲
          └────────────────┼──────────────────────────┘
                           ▼
                  ┌──────────────────┐
                  │  Redis           │
                  │  cache + broker  │
                  └──────────────────┘
```

---

## 🛠️ Tech Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| **Backend** | FastAPI + Python 3.11 | Async, great ecosystem, fast prototyping |
| **ORM** | SQLAlchemy 2.0 async + asyncpg | Type-safe, modern, async-first |
| **Migrations** | Alembic | Industry standard |
| **Task Queue** | Celery 5 + Redis | Battle-tested, supports ETAs, retries |
| **Code Parsing** | tree-sitter + py-tree-sitter | Incremental, multi-language, production-grade |
| **Graph DB** | Neo4j 5 (Community) | Best-in-class for code relationship graphs |
| **Vector DB** | Qdrant | Fast, open-source, filterable |
| **Storage** | MinIO (S3-compatible) | Self-hosted, free |
| **Cache** | Redis 7 | Session, rate limit, LRU cache |
| **LLM** | Groq API (free) — Llama 3.3 70B | Fast, free tier, excellent code understanding |
| **Backup LLM** | Google Gemini 1.5 Flash (free) | 1M context window for large files |
| **Embeddings** | HuggingFace (free) — `nomic-embed-code` | Code-optimized embeddings |
| **Frontend** | Next.js 14 App Router + TypeScript | Modern, SEO, great DX |
| **Styling** | Tailwind CSS + shadcn/ui style | Clean, consistent |
| **State** | Zustand + TanStack Query | Minimal, powerful |
| **Code Highlighting** | Shiki | Server-side, VS Code themes |
| **Diff Viewer** | react-diff-viewer-continued | Battle-tested |
| **Graph Viz** | Cytoscape.js | Best for code graphs (not D3 complexity) |
| **Auth** | JWT (HS256) + Argon2 | Secure, simple |
| **Payments** | Razorpay (test mode, no CC) | INR billing |
| **CI/CD** | GitHub Actions | Free for public repos |
| **Infra** | Docker Compose | Local dev + single-server deploy |

---

## 📁 Directory Structure

```
codelens/
├── apps/
│   ├── api/
│   │   ├── app/
│   │   │   ├── core/           # DB, security, redis, celery, storage, neo4j, qdrant
│   │   │   ├── middleware/     # auth, rate_limit, audit, error_handler
│   │   │   ├── models/         # SQLAlchemy models
│   │   │   ├── schemas/        # Pydantic schemas
│   │   │   ├── repositories/   # Data access layer
│   │   │   ├── services/       # Business logic
│   │   │   │   ├── parser/     # tree-sitter AST service
│   │   │   │   ├── rag/        # hybrid retrieval, reranking
│   │   │   │   ├── llm/        # Groq/Gemini wrappers
│   │   │   │   ├── migration/  # code transform engine
│   │   │   │   ├── graph/      # Neo4j service
│   │   │   │   └── metrics/    # code quality metrics
│   │   │   ├── routers/        # API endpoints
│   │   │   ├── tasks/          # Celery tasks
│   │   │   ├── config.py
│   │   │   └── main.py
│   │   ├── migrations/
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── pyproject.toml
│   └── web/
│       ├── src/
│       │   ├── app/            # Next.js pages
│       │   ├── components/     # UI components
│       │   └── lib/            # API client, store, utils
│       ├── Dockerfile
│       └── package.json
├── docker-compose.yml
├── Makefile
├── .env.example
└── README.md
```

---

## 🗄️ Database Schema

### PostgreSQL

```sql
-- Users & Auth
users (id UUID PK, email, name, password_hash, role, created_at, last_login)
organizations (id UUID PK, name, slug, plan, github_installation_id, created_at)
org_members (org_id FK, user_id FK, role ENUM[owner,admin,developer,viewer])
api_keys (id UUID PK, user_id FK, key_hash, name, last_used_at, expires_at)

-- Repositories
repositories (id UUID PK, org_id FK, name, full_name, url, provider ENUM[github,gitlab,bitbucket,local],
              default_branch, primary_language, total_files, total_functions, total_lines,
              analysis_status ENUM[pending,indexing,ready,failed], last_analyzed_at,
              github_repo_id, private, created_at)

-- Analysis Jobs
analysis_jobs (id UUID PK, repo_id FK, job_type ENUM[full,incremental,migration,review,query],
               status ENUM[queued,running,completed,failed,cancelled],
               progress FLOAT, current_step TEXT, result JSONB, error TEXT,
               started_at, completed_at, created_at)

-- Code Structure (populated during analysis)
code_files (id UUID PK, repo_id FK, file_path, language, line_count,
            complexity_score FLOAT, maintainability_index FLOAT,
            last_modified, git_commit_hash, ast_hash, has_tests BOOL)

code_functions (id UUID PK, file_id FK, repo_id FK, name, full_qualified_name,
                start_line, end_line, parameters JSONB, return_type,
                cyclomatic_complexity INT, cognitive_complexity INT,
                docstring, is_async, is_public, body_hash)

code_classes (id UUID PK, file_id FK, repo_id FK, name, start_line, end_line,
              base_classes JSONB, method_count, property_count,
              coupling_score FLOAT, cohesion_score FLOAT)

-- Metrics History (for trends)
code_metrics_snapshots (id UUID PK, repo_id FK, snapshot_at TIMESTAMP,
                        avg_complexity FLOAT, total_debt_hours FLOAT,
                        test_coverage FLOAT, duplicate_ratio FLOAT,
                        total_issues JSONB, metrics_by_language JSONB)

-- Issues Found
code_issues (id UUID PK, repo_id FK, file_id FK, issue_type ENUM[complexity,security,smell,duplicate,dead_code],
             severity ENUM[critical,high,medium,low,info],
             title, description, line_start, line_end,
             auto_fixable BOOL, fix_suggestion TEXT, suppressed BOOL)

-- Migration Jobs
migration_jobs (id UUID PK, repo_id FK, migration_type, status,
                plan JSONB, files_migrated INT, files_total INT,
                test_pass_rate FLOAT, diff_url TEXT)

-- Chat/Query History
query_sessions (id UUID PK, repo_id FK, user_id FK, created_at)
query_messages (id UUID PK, session_id FK, role ENUM[user,assistant],
                content TEXT, sources JSONB, created_at)

-- Subscriptions & Billing
subscriptions (id UUID PK, org_id FK, plan ENUM[starter,pro,team,enterprise],
               status, razorpay_subscription_id, current_period_end)
usage_records (id UUID PK, org_id FK, resource ENUM[query,analysis,migration],
               count INT, period_start, period_end)
```

---

## 🧠 AI/ML Strategy (Free APIs Only)

### LLM Layer
| Task | Model | Why |
|------|-------|-----|
| Code Q&A / Chat | Groq `llama-3.3-70b-versatile` (free) | Fast (200+ tokens/sec), 8K context |
| Large file analysis | Gemini 1.5 Flash (free, 1M context) | Handles entire large files |
| Embeddings | HuggingFace `nomic-ai/nomic-embed-text-v1.5` (free) | 8192 token context, code-optimized |
| Code migrations | Groq `llama-3.3-70b-versatile` | Best open model for code transforms |
| PR review | Groq with structured output | Fast turnaround |

### RAG Design (AST-Aware Hybrid Retrieval)

```
Query: "How does the rate limiter work?"
  │
  ▼
Query Expansion (Groq) → ["rate limiting", "throttle", "request quota", "Redis sliding window"]
  │
  ├─── Vector Search (Qdrant) ──┐
  │    nomic embeddings         │
  │                             ▼
  ├─── BM25 Search ────────────▶ Reciprocal Rank Fusion (top-20)
  │    (tantivy via Python)     │
  │                             ▼
  └─── Graph Expansion ────────▶ Neo4j: callers/callees of matched functions
       (Neo4j Cypher)
                                ▼
                         Cross-Encoder Reranker (top-5)
                         (HuggingFace cross-encoder/ms-marco-MiniLM)
                                ▼
                         Context Assembly (code + graph + file structure)
                                ▼
                         Groq LLM → Answer with source citations
```

### Multi-Level Indexing
- **Function level** — Each function as a chunk (code + docstring + signature)
- **Class level** — Class with all methods summarized
- **File level** — Module-level summary
- **Architecture level** — Package/directory summaries generated by LLM

---

## 🌐 API Design

```
# Auth
POST   /api/v1/auth/signup
POST   /api/v1/auth/login
GET    /api/v1/auth/me
PUT    /api/v1/auth/me
POST   /api/v1/auth/api-keys        # Generate API key

# Repositories
GET    /api/v1/repos                # List repos (paginated)
POST   /api/v1/repos                # Add repo (URL or GitHub install)
GET    /api/v1/repos/:id            # Repo detail + analysis status
DELETE /api/v1/repos/:id
POST   /api/v1/repos/:id/analyze    # Start/re-trigger analysis
GET    /api/v1/repos/:id/status     # SSE stream of analysis progress
GET    /api/v1/repos/:id/files      # File tree with metrics
GET    /api/v1/repos/:id/metrics    # Quality metrics + trends
GET    /api/v1/repos/:id/issues     # List detected issues
GET    /api/v1/repos/:id/graph      # Dependency graph data
GET    /api/v1/repos/:id/hotfiles   # Most changed + complex files

# Code Exploration
GET    /api/v1/repos/:id/files/:file_path  # File content + AST metadata
POST   /api/v1/repos/:id/explain           # Explain a function/class/file
POST   /api/v1/repos/:id/impact            # Impact analysis for a change
POST   /api/v1/repos/:id/search            # Semantic + keyword code search

# Chat / Q&A
GET    /api/v1/repos/:id/sessions          # List chat sessions
POST   /api/v1/repos/:id/sessions          # New session
POST   /api/v1/repos/:id/sessions/:sid/query  # Ask question (SSE stream)
DELETE /api/v1/repos/:id/sessions/:sid    # Delete session

# Migration
POST   /api/v1/repos/:id/migration/plan   # Generate migration plan
POST   /api/v1/repos/:id/migration/start  # Start migration job
GET    /api/v1/repos/:id/migration/:mid/status  # SSE progress stream
GET    /api/v1/repos/:id/migration/:mid/diff    # Get migration diff
POST   /api/v1/repos/:id/migration/:mid/apply   # Apply to repo branch

# PR Review
POST   /api/v1/review                     # Submit diff for AI review
GET    /api/v1/review/:id                 # Get review result

# Webhooks
POST   /api/v1/webhooks/github            # GitHub App webhook

# Billing
GET    /api/v1/billing/plans
GET    /api/v1/billing/subscription
POST   /api/v1/billing/checkout
POST   /api/v1/billing/webhook

# Admin
GET    /api/v1/admin/users
GET    /api/v1/admin/stats
```

---

## 🎨 Frontend Pages

| Page | Route | Description |
|------|-------|-------------|
| Landing | `/` | YC-style marketing page |
| Login | `/auth/login` | |
| Signup | `/auth/signup` | |
| Dashboard | `/dashboard` | Repo list, global stats, recent activity |
| Add Repo | `/dashboard/repos/new` | URL input or GitHub OAuth connect |
| Repo Overview | `/dashboard/repos/:id` | File tree, metrics summary, issue count |
| Code Explorer | `/dashboard/repos/:id/explore` | File browser + AI explain sidebar |
| Metrics | `/dashboard/repos/:id/metrics` | Complexity charts, trends, hot files |
| Issues | `/dashboard/repos/:id/issues` | Issues list with filters, severity |
| Chat | `/dashboard/repos/:id/chat` | Multi-turn Q&A with code citations |
| Search | `/dashboard/repos/:id/search` | Semantic code search |
| Graph | `/dashboard/repos/:id/graph` | Interactive dependency graph (Cytoscape) |
| Migration | `/dashboard/repos/:id/migration` | Migration wizard + diff viewer |
| PR Review | `/dashboard/review` | Paste diff → get AI review |
| Settings | `/dashboard/settings` | Profile, API keys, org settings |
| Billing | `/dashboard/billing` | Plans + subscription management |

---

## 🔐 Environment Variables (.env)

```bash
# === REQUIRED ===
SECRET_KEY=                      # openssl rand -hex 32
DATABASE_URL=                    # postgresql+asyncpg://...
REDIS_URL=                       # redis://localhost:6379/0
GROQ_API_KEY=                    # console.groq.com (FREE, no CC)

# === STORAGE ===
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=codelens_minio
MINIO_SECRET_KEY=codelens_minio_secret
MINIO_BUCKET=codelens-repos

# === NEO4J ===
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=codelens_neo4j_secret

# === QDRANT ===
QDRANT_HOST=localhost
QDRANT_PORT=6333

# === AI (FREE) ===
# Groq — https://console.groq.com (sign up, get key, no CC)
GROQ_API_KEY=
GROQ_MODEL=llama-3.3-70b-versatile

# Google Gemini — https://aistudio.google.com (free, no CC)
GOOGLE_GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash

# HuggingFace — https://huggingface.co/settings/tokens (free)
HUGGINGFACE_API_KEY=
EMBEDDING_MODEL=nomic-ai/nomic-embed-text-v1.5

# === GITHUB INTEGRATION (OPTIONAL) ===
GITHUB_APP_ID=
GITHUB_APP_PRIVATE_KEY=
GITHUB_WEBHOOK_SECRET=

# === BILLING (OPTIONAL, test mode no CC) ===
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=

# === NOTIFICATIONS (OPTIONAL) ===
RESEND_API_KEY=                  # resend.com (100 emails/day free)

# === APP CONFIG ===
ENVIRONMENT=development
CORS_ORIGINS=http://localhost:3000
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## 🚦 Implementation Plan (16 Todos)

1. **PLAN.md** — This document ✅
2. **Project Foundation** — Root config, directory scaffold, .env.example, .gitignore, Makefile
3. **Backend Core** — FastAPI app factory, config, constants, exceptions, DB, security, Redis, MinIO, Celery, Neo4j, Qdrant
4. **Code Parser Service** — tree-sitter integration (12 languages), AST traversal, metric calculators, anti-pattern detectors, incremental parse
5. **ORM Models & Alembic** — 14 models, async Alembic setup
6. **Pydantic Schemas** — 9 schema modules covering all API surfaces
7. **Repository & Service Layer** — 7 repos + 8 services (auth, ingestion, parser, metrics, search, migration, graph, chat)
8. **RAG & Vector Pipeline** — Multi-level chunking, Qdrant collections, hybrid retrieval, RRF, reranking, eval pipeline
9. **AI & LLM Service Layer** — Groq/Gemini wrappers, code explanation, chat, PR review, migration transforms, test gen, commit messages
10. **Neo4j Knowledge Graph** — Node/edge schema, graph builder, centrality analysis, circular dep detection, Cypher query service
11. **API Routers & Streams** — 9 router modules, SSE streams for job progress, WebSocket for live chat
12. **Celery Tasks** — 4 task modules, dead-letter queues, retry logic, progress tracking via Redis
13. **Frontend Scaffold & UI Components** — Next.js 14 setup, 12+ UI components including CodeBlock (shiki), DiffViewer, ProgressBar, GraphCanvas
14. **Frontend Pages** — 14 pages including dashboard, code explorer, metrics charts, chat, migration wizard, graph viewer
15. **Infrastructure & CI/CD** — Dockerfiles, docker-compose.yml, GitHub Actions CI, Makefile
16. **Tests & README** — Pytest suite, README with architecture diagram, benchmark table, quickstart

---

## 📊 Benchmark Targets (For Portfolio)

| Metric | Target | Proves |
|--------|--------|--------|
| Retrieval Precision@5 | > 0.80 | Production-quality RAG |
| Code explanation BLEU | > 0.72 | LLM works well with retrieval |
| Migration test pass rate (Py2→3) | > 88% | Rule engine is solid |
| Full repo analysis (10K files) | < 8 min | Parallel workers, efficient parsing |
| Query latency p95 | < 4 sec | Backend is optimized |
| Memory usage (worker) | < 2 GB | Efficient, deployable |

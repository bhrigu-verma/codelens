"""Application-wide constants and enumerations."""

from enum import StrEnum


class UserRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    DEVELOPER = "developer"
    VIEWER = "viewer"


class SubscriptionPlan(StrEnum):
    STARTER = "starter"
    PRO = "pro"
    TEAM = "team"
    ENTERPRISE = "enterprise"


class RepositoryProvider(StrEnum):
    GITHUB = "github"
    GITLAB = "gitlab"
    BITBUCKET = "bitbucket"
    LOCAL = "local"
    URL = "url"


class AnalysisStatus(StrEnum):
    PENDING = "pending"
    CLONING = "cloning"
    INDEXING = "indexing"
    EMBEDDING = "embedding"
    BUILDING_GRAPH = "building_graph"
    READY = "ready"
    FAILED = "failed"
    OUTDATED = "outdated"


class JobType(StrEnum):
    FULL_ANALYSIS = "full_analysis"
    INCREMENTAL = "incremental"
    MIGRATION = "migration"
    REVIEW = "review"
    QUERY = "query"
    METRICS = "metrics"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"


class ProgrammingLanguage(StrEnum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    GO = "go"
    JAVA = "java"
    KOTLIN = "kotlin"
    RUST = "rust"
    RUBY = "ruby"
    PHP = "php"
    C = "c"
    CPP = "cpp"
    SWIFT = "swift"
    UNKNOWN = "unknown"


class IssueSeverity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class IssueType(StrEnum):
    # Code smell
    GOD_CLASS = "god_class"
    LONG_METHOD = "long_method"
    FEATURE_ENVY = "feature_envy"
    DUPLICATE_CODE = "duplicate_code"
    DEAD_CODE = "dead_code"
    MAGIC_NUMBER = "magic_number"
    SHOTGUN_SURGERY = "shotgun_surgery"
    DEEP_NESTING = "deep_nesting"
    # Security
    SQL_INJECTION = "sql_injection"
    HARDCODED_SECRET = "hardcoded_secret"
    INSECURE_DESERIALIZATION = "insecure_deserialization"
    PATH_TRAVERSAL = "path_traversal"
    XSS_VECTOR = "xss_vector"
    WEAK_CRYPTO = "weak_crypto"
    OPEN_REDIRECT = "open_redirect"
    # Complexity
    HIGH_CYCLOMATIC = "high_cyclomatic"
    HIGH_COGNITIVE = "high_cognitive"
    # Dependencies
    CIRCULAR_DEPENDENCY = "circular_dependency"
    OUTDATED_DEPENDENCY = "outdated_dependency"
    VULNERABLE_DEPENDENCY = "vulnerable_dependency"


class MigrationType(StrEnum):
    PYTHON2_TO_3 = "python2_to_3"
    CLASS_TO_HOOKS = "class_to_hooks"
    JS_TO_TS = "js_to_ts"
    COMMONJS_TO_ESM = "commonjs_to_esm"
    SYNC_TO_ASYNC = "sync_to_async"
    EXPRESS_TO_FASTIFY = "express_to_fastify"
    REST_TO_GRAPHQL = "rest_to_graphql"
    JQUERY_TO_VANILLA = "jquery_to_vanilla"


class ChunkLevel(StrEnum):
    FUNCTION = "function"
    CLASS = "class"
    FILE = "file"
    ARCHITECTURE = "architecture"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ReviewSeverity(StrEnum):
    BLOCKER = "blocker"
    MAJOR = "major"
    MINOR = "minor"
    SUGGESTION = "suggestion"
    PRAISE = "praise"


# File extension → language mapping
EXTENSION_TO_LANGUAGE: dict[str, ProgrammingLanguage] = {
    ".py": ProgrammingLanguage.PYTHON,
    ".js": ProgrammingLanguage.JAVASCRIPT,
    ".mjs": ProgrammingLanguage.JAVASCRIPT,
    ".cjs": ProgrammingLanguage.JAVASCRIPT,
    ".ts": ProgrammingLanguage.TYPESCRIPT,
    ".tsx": ProgrammingLanguage.TYPESCRIPT,
    ".go": ProgrammingLanguage.GO,
    ".java": ProgrammingLanguage.JAVA,
    ".kt": ProgrammingLanguage.KOTLIN,
    ".rs": ProgrammingLanguage.RUST,
    ".rb": ProgrammingLanguage.RUBY,
    ".php": ProgrammingLanguage.PHP,
    ".c": ProgrammingLanguage.C,
    ".h": ProgrammingLanguage.C,
    ".cpp": ProgrammingLanguage.CPP,
    ".cc": ProgrammingLanguage.CPP,
    ".cxx": ProgrammingLanguage.CPP,
    ".hpp": ProgrammingLanguage.CPP,
    ".swift": ProgrammingLanguage.SWIFT,
}

# Complexity thresholds (cyclomatic)
COMPLEXITY_LOW = 5
COMPLEXITY_MEDIUM = 10
COMPLEXITY_HIGH = 20
COMPLEXITY_CRITICAL = 50

# Files to skip during analysis
SKIP_DIRECTORIES = {
    ".git", ".svn", ".hg",
    "node_modules", "__pycache__", ".pytest_cache",
    "vendor", "third_party", "third-party",
    ".venv", "venv", "env",
    "dist", "build", "out", ".next",
    "coverage", ".nyc_output",
    "migrations", "alembic",
}

SKIP_FILE_PATTERNS = {
    "*.min.js", "*.min.css", "*.map",
    "*.lock", "package-lock.json", "yarn.lock",
    "*.pb.go", "*_test.go",  # generated
    "*.generated.*",
}

# Subscription limits
PLAN_LIMITS: dict[str, dict[str, int]] = {
    "starter": {"repos": 3, "queries_per_month": 50, "migrations": 0},
    "pro": {"repos": 20, "queries_per_month": 2000, "migrations": 10},
    "team": {"repos": -1, "queries_per_month": -1, "migrations": -1},  # -1 = unlimited
    "enterprise": {"repos": -1, "queries_per_month": -1, "migrations": -1},
}

# Role hierarchy for permission checks
ROLE_HIERARCHY: dict[str, int] = {
    UserRole.OWNER: 100,
    UserRole.ADMIN: 75,
    UserRole.DEVELOPER: 50,
    UserRole.VIEWER: 10,
}

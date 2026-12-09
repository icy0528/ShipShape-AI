"""Static rule data for deterministic technology detection."""

from __future__ import annotations

IGNORED_DIRECTORIES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".idea",
        ".vscode",
        ".venv",
        "venv",
        "node_modules",
        "bower_components",
        "vendor",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".cache",
        "dist",
        "build",
        "target",
        "out",
        "bin",
        "obj",
        ".next",
        ".nuxt",
        ".svelte-kit",
        "coverage",
        ".gradle",
    }
)

COMPOSE_FILENAMES = frozenset(
    {
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yml",
        "compose.yaml",
    }
)

MANIFEST_READ_LIMIT = 512 * 1024
SOURCE_SCAN_LIMIT = 256 * 1024
SOURCE_SCAN_MAX_FILES = 40
MAX_FILES = 5_000

POSTGRES_PYTHON_DEPS = ("asyncpg", "psycopg", "psycopg2", "psycopg2-binary")
POSTGRES_NODE_DEPS = ("pg", "postgres", "@neondatabase/serverless")
MYSQL_PYTHON_DEPS = ("pymysql", "mysqlclient", "mysql-connector-python")
MYSQL_NODE_DEPS = ("mysql", "mysql2")
SQLITE_PYTHON_DEPS = ("aiosqlite", "sqlite3")
SQLITE_NODE_DEPS = ("sqlite3", "better-sqlite3")
REDIS_PYTHON_DEPS = ("redis", "aioredis")
REDIS_NODE_DEPS = ("redis", "ioredis")

PYTHON_FRAMEWORKS = (
    ("fastapi", "FastAPI", "fastapi"),
    ("django", "Django", "django"),
    ("flask", "Flask", "flask"),
)

DEPLOYMENT_FILES = {
    "procfile": ("Procfile", "process manager definition"),
    "vercel.json": ("Vercel", "Vercel deployment configuration"),
    "netlify.toml": ("Netlify", "Netlify deployment configuration"),
    "fly.toml": ("Fly.io", "Fly.io deployment configuration"),
    "render.yaml": ("Render", "Render deployment configuration"),
}

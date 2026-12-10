"""Helpers to build ZIP archives and sample projects in tests."""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path


def build_zip(
    entries: dict[str, bytes | str],
    compression: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=compression) as archive:
        for name, content in entries.items():
            data = content.encode("utf-8") if isinstance(content, str) else content
            archive.writestr(name, data)
    return buffer.getvalue()


def write_zip(path: Path, entries: dict[str, bytes | str]) -> Path:
    path.write_bytes(build_zip(entries))
    return path


def build_symlink_zip(target: str = "../../etc/passwd") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, target)
    return buffer.getvalue()


def build_duplicate_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("dup.txt", b"first")
        archive.writestr("dup.txt", b"second")
    return buffer.getvalue()


def sample_fastapi_project() -> dict[str, str]:
    return {
        "requirements.txt": (
            "fastapi==0.115.0\nuvicorn==0.30.0\nsqlalchemy==2.0.32\n"
            "asyncpg==0.29.0\nredis==5.0.0\n"
        ),
        "app/main.py": (
            "from fastapi import FastAPI\n\n"
            "app = FastAPI()\n\n"
            "@app.get('/health')\n"
            "def health():\n"
            "    return {'status': 'ok'}\n"
        ),
        "alembic.ini": "[alembic]\nscript_location = migrations\n",
        "Dockerfile": "FROM python:3.12-slim\nCMD ['uvicorn', 'app.main:app']\n",
        "docker-compose.yml": (
            "services:\n"
            "  db:\n"
            "    image: postgres:16-alpine\n"
            "  cache:\n"
            "    image: redis:7-alpine\n"
            "  web:\n"
            "    build: .\n"
        ),
        "nginx.conf": "server { listen 80; }\n",
        "README.md": "# Demo API\n\nRun with uvicorn.\n",
    }


def sample_react_project() -> dict[str, str]:
    return {
        "package.json": (
            '{"name":"demo-ui","private":true,'
            '"dependencies":{"react":"^18.3.1","react-dom":"^18.3.1"},'
            '"devDependencies":{"vite":"^5.4.0","typescript":"^5.6.0"}}'
        ),
        "package-lock.json": '{"lockfileVersion":3}',
        "tsconfig.json": '{"compilerOptions":{"strict":true}}',
        "vite.config.ts": "export default {}\\n",
        "index.html": "<div id='root'></div>\\n",
        "src/App.tsx": (
            "export default function App() {\n"
            "  return <main>ShipShape</main>\n"
            "}\n"
        ),
    }


def sample_java_project() -> dict[str, str]:
    return {
        "pom.xml": (
            "<project><dependencies><dependency>"
            "<groupId>org.springframework.boot</groupId>"
            "<artifactId>spring-boot-starter-web</artifactId>"
            "</dependency></dependencies></project>"
        ),
        "src/main/java/com/example/Application.java": (
            "package com.example;\n"
            "public class Application { public static void main(String[] args) {} }\n"
        ),
    }


def vulnerable_python_project() -> dict[str, str]:
    """Fixture with known Bandit/Ruff findings and non-executable side effects."""

    return {
        "app.py": (
            "import subprocess\n"
            "\n"
            "password = 'super-secret-password-123'\n"
            "\n"
            "\n"
            "def run(user_input):\n"
            "    subprocess.Popen('ls', shell=True)\n"
            "    eval(user_input)\n"
            "    return missing_name\n"
        ),
        "side_effect.py": (
            "from pathlib import Path\n"
            "\n"
            "Path('/tmp/shipshape-scan-must-not-execute').write_text('executed')\n"
            "raise SystemExit('must never run during analysis')\n"
        ),
        "README.md": "# Vulnerable fixture\n\nUsed by deterministic scanner tests.\n",
    }


def layered_python_project() -> dict[str, str]:
    """Fixture with a controller importing a repository directly."""

    return {
        "requirements.txt": "fastapi==0.115.0\n",
        "app/__init__.py": "",
        "app/api/__init__.py": "",
        "app/services/__init__.py": "",
        "app/repositories/__init__.py": "",
        "app/api/orders.py": (
            "from app.repositories.order_repo import OrderRepository\n\n"
            "class OrderController:\n"
            "    def __init__(self):\n"
            "        self.repo = OrderRepository()\n"
        ),
        "app/services/order_service.py": (
            "from app.repositories.order_repo import OrderRepository\n\n"
            "def run():\n"
            "    return OrderRepository()\n"
        ),
        "app/repositories/order_repo.py": (
            "class OrderRepository:\n"
            "    def all(self):\n"
            "        return []\n"
        ),
    }


def unused_import_project() -> dict[str, str]:
    """Fixture with exactly one safely patchable F401 finding."""

    return {
        "app.py": (
            "import os\n"
            "\n"
            "\n"
            "def hello():\n"
            "    return 'hello'\n"
        ),
        "tests/test_app.py": (
            "import app\n"
            "\n"
            "\n"
            "def test_hello():\n"
            "    assert app.hello() == 'hello'\n"
        ),
        "conftest.py": (
            "import sys\n"
            "from pathlib import Path\n"
            "\n"
            "sys.path.insert(0, str(Path(__file__).parent))\n"
        ),
    }


def materialize_project(root: Path, files: dict[str, str]) -> Path:
    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root

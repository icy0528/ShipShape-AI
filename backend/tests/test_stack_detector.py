"""Deterministic stack detection tests, including counter-evidence."""

from __future__ import annotations

from pathlib import Path

from app.analyzers.stack_detector import detect_project_profile
from app.schemas.project import ProjectProfile
from tests.helpers import (
    materialize_project,
    sample_fastapi_project,
    sample_java_project,
    sample_react_project,
)


def by_key(profile: ProjectProfile, attribute: str) -> dict:
    return {item.key: item for item in getattr(profile, attribute)}


def assert_evidence_paths_exist(root: Path, profile: ProjectProfile) -> None:
    groups = (
        profile.languages,
        profile.frameworks,
        profile.package_managers,
        profile.databases,
        profile.caches,
        profile.deployment,
    )
    for group in groups:
        for technology in group:
            assert technology.confidence_reason
            for evidence in technology.evidence:
                assert evidence.path
                assert not Path(evidence.path).is_absolute()
                assert (root / evidence.path).exists(), evidence.path


def test_fastapi_project_is_detected_with_evidence(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "api", sample_fastapi_project())

    profile = detect_project_profile(root)

    assert profile.primary_language == "Python"
    languages = by_key(profile, "languages")
    assert languages["python"].confidence == "high"

    frameworks = by_key(profile, "frameworks")
    assert frameworks["fastapi"].confidence == "high"

    assert by_key(profile, "package_managers")["pip"].confidence == "high"
    assert by_key(profile, "databases")["postgresql"].confidence == "high"
    assert by_key(profile, "caches")["redis"].confidence == "high"

    deployment = by_key(profile, "deployment")
    assert deployment["docker"].confidence == "high"
    assert deployment["docker_compose"].confidence == "high"
    assert deployment["nginx"].confidence == "high"

    assert profile.deep_analysis_supported is True
    assert profile.supported_analyzers == ["file_inventory", "stack_detection"]
    assert profile.file_stats.total_files == 7
    assert profile.file_stats.by_extension["py"] == 1
    assert any("不包含安全扫描结论" in item for item in profile.capability_limitations)
    assert any("Dockerfile" in item for item in profile.capability_limitations)
    assert_evidence_paths_exist(root, profile)


def test_react_typescript_project_is_detected(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "ui", sample_react_project())

    profile = detect_project_profile(root)

    assert profile.primary_language == "TypeScript"
    frameworks = by_key(profile, "frameworks")
    assert frameworks["react"].confidence == "high"
    assert frameworks["nodejs"].confidence == "medium"
    assert by_key(profile, "package_managers")["npm"].confidence == "high"
    assert by_key(profile, "languages")["typescript"].confidence == "high"
    assert profile.deep_analysis_supported is True
    assert_evidence_paths_exist(root, profile)


def test_java_spring_is_detected_but_not_deep_supported(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "java", sample_java_project())

    profile = detect_project_profile(root)

    assert profile.primary_language == "Java"
    assert by_key(profile, "languages")["java"].confidence == "high"
    assert by_key(profile, "frameworks")["spring_boot"].confidence == "high"
    assert by_key(profile, "package_managers")["maven"].confidence == "high"
    assert profile.deep_analysis_supported is False
    assert any("Java" in item for item in profile.capability_limitations)
    assert_evidence_paths_exist(root, profile)


def test_dockerfile_alone_does_not_imply_language_or_quality(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "docker-only", {"Dockerfile": "FROM alpine:3.20\n"}
    )

    profile = detect_project_profile(root)

    assert profile.primary_language is None
    assert profile.languages == []
    assert profile.frameworks == []
    assert by_key(profile, "deployment")["docker"].confidence == "high"
    assert any("不代表项目已正确容器化" in item for item in profile.capability_limitations)
    assert profile.deep_analysis_supported is False


def test_readme_claims_are_not_used_as_evidence(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "readme-only",
        {
            "README.md": (
                "# Stack\n\nThis project uses React, FastAPI, PostgreSQL, "
                "Redis and Docker.\n"
            )
        },
    )

    profile = detect_project_profile(root)

    assert profile.languages == []
    assert profile.frameworks == []
    assert profile.databases == []
    assert profile.caches == []
    assert profile.deployment == []
    assert profile.primary_language is None


def test_broken_package_json_degrades_confidence(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "broken",
        {
            "package.json": "{not valid json",
            "src/index.js": "console.log('hello')\n",
        },
    )

    profile = detect_project_profile(root)

    javascript = by_key(profile, "languages")["javascript"]
    assert javascript.confidence == "medium"
    assert any("package.json" in item for item in profile.capability_limitations)


def test_typescript_without_config_is_medium_confidence(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "ts", {"src/App.tsx": "export default 1\n"})

    profile = detect_project_profile(root)

    assert by_key(profile, "languages")["typescript"].confidence == "medium"
    assert profile.primary_language == "TypeScript"


def test_package_json_without_lock_uses_medium_confidence(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "npm",
        {
            "package.json": '{"name":"demo","dependencies":{"express":"^4.19.0"}}',
            "index.js": "console.log('demo')\n",
        },
    )

    profile = detect_project_profile(root)

    assert by_key(profile, "package_managers")["npm"].confidence == "medium"
    assert by_key(profile, "frameworks")["express"].confidence == "high"

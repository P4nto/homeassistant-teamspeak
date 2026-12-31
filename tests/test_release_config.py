"""Tests for the release configuration."""

from __future__ import annotations

from pathlib import Path

import yaml

CI_FILE = Path(".gitlab-ci.yml")
PLAIN_TAG_RULE = r"$CI_COMMIT_TAG =~ /^\d+\.\d+\.\d+$/"


def _rule_conditions(job_name: str) -> list[str]:
    config = yaml.safe_load(CI_FILE.read_text())
    return [rule.get("if") for rule in config[job_name]["rules"]]


def test_release_rules_accept_only_plain_semver() -> None:
    """Tag pipelines must use plain X.Y.Z tags for every release job."""
    for job_name in ("check-version", "create-release", "mirror-github"):
        assert PLAIN_TAG_RULE in _rule_conditions(job_name), job_name


def test_preflight_blocks_release_creation() -> None:
    """A failed preflight must prevent the GitLab release."""
    needs = yaml.safe_load(CI_FILE.read_text())["create-release"]["needs"]
    assert "release-preflight" in needs


def test_mirror_reads_notes_before_tag_push() -> None:
    """The tag must never be pushed before the notes artifact was read."""
    script = yaml.safe_load(CI_FILE.read_text())["mirror-github"]["script"]
    text = "\n".join(script)
    tag_push = "refs/tags/${CI_COMMIT_TAG}:refs/tags/"
    assert text.index("cat release_notes.txt") < text.index(tag_push)


def test_mirror_does_not_force_push() -> None:
    """Divergence must fail instead of overwriting GitHub history."""
    assert "git push --force" not in CI_FILE.read_text()


def test_default_branch_mirror_keeps_release_job_optional() -> None:
    """A default-branch pipeline has no release job and must still mirror."""
    needs = yaml.safe_load(CI_FILE.read_text())["mirror-github"]["needs"]
    entry = next(item for item in needs if item["job"] == "create-release")
    assert entry["optional"] is True


def test_ci_has_no_legacy_tag_stripping() -> None:
    """The legacy v-prefix and tag stripping must be gone."""
    text = CI_FILE.read_text()
    assert "v?" not in text
    assert "${CI_COMMIT_TAG#v}" not in text


def _ci() -> dict:
    return yaml.safe_load(CI_FILE.read_text())


def _job_needs(job_name: str) -> list[str]:
    """Return normalized job names from a job's needs list."""
    names: list[str] = []
    for item in _ci()[job_name].get("needs", []):
        names.append(item["job"] if isinstance(item, dict) else item)
    return names


def test_requirements_dev_pins_supported_toolchain() -> None:
    """Development pins match HA 2026.12.4 and the CI tool versions."""
    lines = set(Path("requirements-dev.txt").read_text().splitlines())
    assert {
        "homeassistant==2026.12.4",
        "pytest-homeassistant[bluetooth]==2026.12.4",
        "ruff==0.17.8",
        "mypy==2.5.0",
        "bandit==1.9.4",
    } <= lines


def test_lint_uses_single_source_requirements_dev() -> None:
    """Lint installs requirements-dev.txt instead of a second ruff pin."""
    ci_text = CI_FILE.read_text()
    assert "ruff==" not in ci_text
    script = "\n".join(_ci()["lint"]["script"])
    assert "requirements-dev.txt" in script


def test_mypy_and_bandit_jobs_gate_releases() -> None:
    """Static typing and security lint run in CI and block releases."""
    ci = _ci()
    for job_name, command in (
        ("mypy", "mypy"),
        ("bandit", "bandit -r custom_components/teamspeak"),
    ):
        assert job_name in ci, job_name
        script = "\n".join(ci[job_name]["script"])
        assert "requirements-dev.txt" in script
        assert command in script
        assert "--ignore-missing-imports" not in script
        assert job_name in _job_needs("create-release")
        assert job_name in _job_needs("mirror-github")


def test_hassfest_pinned_and_latest_is_non_blocking() -> None:
    """Pinned hassfest gates releases; latest runs informatively only."""
    ci = _ci()
    assert (
        ci["hassfest"]["image"]["name"] == "ghcr.io/home-assistant/hassfest:2026.12.4"
    )
    latest = ci["hassfest-latest"]
    assert latest["image"]["name"] == "ghcr.io/home-assistant/hassfest:latest"
    assert latest["allow_failure"] is True
    assert "hassfest-latest" not in _job_needs("create-release")
    assert "hassfest-latest" not in _job_needs("mirror-github")


def test_pip_audit_runs_informatively_in_isolated_venv() -> None:
    """pip-audit reports dependency advisories without breaking core pins."""
    ci = _ci()
    job = ci["pip-audit"]
    assert job["allow_failure"] is True
    script = "\n".join(job["script"])
    assert "pip-audit==" in script
    assert "venv" in script
    assert "requirements-dev.txt" in script
    assert "pip-audit" not in _job_needs("create-release")
    assert "pip-audit" not in _job_needs("mirror-github")
    assert "pip-audit" not in Path("requirements-dev.txt").read_text()


def test_mirror_reads_token_from_env_without_storing_it_on_disk() -> None:
    """No credential store and no .git-credentials file with the token."""
    text = CI_FILE.read_text()
    assert "credential.helper store" not in text
    assert ".git-credentials" not in text
    before_script = "\n".join(_ci()["mirror-github"]["before_script"])
    assert "credential.helper" in before_script
    assert "${GITHUB_TOKEN}" in before_script
    assert "https://x-access-token:" not in before_script

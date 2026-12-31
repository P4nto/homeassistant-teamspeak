"""Tests for user-facing metadata and documentation links."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

GITHUB_REPO = "https://github.com/P4nto/homeassistant-teamspeak"
README_URL = f"{GITHUB_REPO}#readme"
ISSUES_URL = f"{GITHUB_REPO}/issues"


def test_manifest_points_users_to_github() -> None:
    """Manifest links must match the GitHub-based installation docs."""
    manifest = json.loads(Path("custom_components/teamspeak/manifest.json").read_text())
    assert manifest["documentation"] == README_URL
    assert manifest["issue_tracker"] == ISSUES_URL


def test_config_flow_uses_the_same_documentation_url() -> None:
    """The setup flow must not send users to a different tracker."""
    source = Path("custom_components/teamspeak/config_flow.py").read_text()
    assert f'DESCRIPTION_URL = "{README_URL}"' in source


def test_contributing_separates_github_and_gitlab() -> None:
    """GitLab hosts development; public bug reports belong on GitHub."""
    text = Path("CONTRIBUTING.md").read_text()
    assert "GitHub issues" in text
    assert "GitLab is used to host code and to track issues" not in text


def test_contributing_marks_v052_as_removed() -> None:
    """The deleted v0.5.2 tag must not be described as still present."""
    text = Path("CONTRIBUTING.md").read_text()
    assert "points at the wrong commit" not in text
    assert "`v0.5.2` tag was removed" in text


def test_readme_documents_query_port() -> None:
    """The configurable ServerQuery port must appear in setup instructions."""
    text = Path("README.md").read_text()
    assert "ServerQuery port" in text


def test_manifest_has_no_third_party_requirements_and_network_connectivity() -> None:
    """The native client drops ts3 and declares local network connectivity."""
    manifest = json.loads(Path("custom_components/teamspeak/manifest.json").read_text())
    assert not manifest.get("requirements")
    assert manifest["connectivity"] == ["network"]


def test_requirements_dev_has_no_ts3() -> None:
    """Development dependencies no longer pull unmaintained ts3/telnetlib."""
    text = Path("requirements-dev.txt").read_text()
    assert "ts3" not in text


def test_requirements_dev_installs_pytest_homeassistant_bluetooth_extra() -> None:
    """pytest-homeassistant[bluetooth] pins habluetooth to a compatible release.

    Without the extra, home-assistant-bluetooth only requires habluetooth>=4.0
    and pip pulls a newer major version whose util.recover_adapter no longer
    matches pytest-homeassistant's autouse bluetooth fixtures.
    """
    lines = Path("requirements-dev.txt").read_text().splitlines()
    assert any(line.startswith("pytest-homeassistant[bluetooth]==") for line in lines)


def test_readme_documents_uptime_seconds_and_attribute_minimization() -> None:
    """README documents numeric uptime in seconds and dropped client lists."""
    text = Path("README.md").read_text()
    assert "localized to the Home Assistant language" not in text
    assert "German and English labels are built in" not in text
    assert "`s`" in text and "duration" in text
    assert "`clients` and `channels` attributes are no longer exposed" in text


def test_status_state_translations_cover_supported_states() -> None:
    """strings.json and translations stay in sync for status states."""
    base = Path("custom_components/teamspeak")
    expected = {"online", "offline", "starting", "stopping"}
    for relative in ("strings.json", "translations/en.json", "translations/de.json"):
        data = json.loads((base / relative).read_text())
        state_map = data["entity"]["sensor"]["status"]["state"]
        assert set(state_map) == expected


def test_mypy_config_checks_annotated_integration() -> None:
    """pyproject.toml configures strict-enough mypy defaults for the package."""
    pyproject = tomllib.loads(Path("pyproject.toml").read_text())
    mypy = pyproject["tool"]["mypy"]
    assert mypy["python_version"] == "3.14"
    assert mypy["files"] == ["custom_components/teamspeak"]
    assert mypy["check_untyped_defs"] is True
    assert mypy["no_implicit_optional"] is True
    assert mypy.get("ignore_missing_imports", False) is False


def _strip_marketplace_excluded(readme: str) -> str:
    """Apply HA 2026.12 Marketplace exclude markers (outside code blocks)."""
    kept: list[str] = []
    excluded_depth = 0
    in_fence = False
    fence_marker = ""
    for line in readme.splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            if not in_fence:
                in_fence = True
                fence_marker = stripped[:3]
            elif stripped.startswith(fence_marker):
                in_fence = False
            if excluded_depth == 0:
                kept.append(line)
            continue

        if not in_fence:
            if "<!-- ha-marketplace:exclude-start -->" in line:
                excluded_depth += 1
                continue
            if "<!-- ha-marketplace:exclude-end -->" in line:
                assert excluded_depth > 0, "end marker without start marker"
                excluded_depth -= 1
                continue
        if excluded_depth == 0:
            kept.append(line)

    assert excluded_depth == 0, "unclosed ha-marketplace:exclude-start marker"
    return "\n".join(kept)


def test_readme_marketplace_markers_hide_git_only_sections() -> None:
    """Installation and local development are excluded from Marketplace."""
    text = Path("README.md").read_text()
    assert text.count("<!-- ha-marketplace:exclude-start -->") >= 1
    marketplace_view = _strip_marketplace_excluded(text)
    assert "## Installation" not in marketplace_view
    assert "## Local development" not in marketplace_view
    assert "## Configuration" in marketplace_view
    assert "## Security" in marketplace_view
    # GitHub rendering still shows everything between the HTML comments.
    assert "## Installation" in text and "## Local development" in text


def test_dev_docs_reference_pinned_ha_and_mypy_bandit() -> None:
    """README, devcontainer docs and tasks mention HA 2026.12.4, mypy, bandit."""
    for relative in ("README.md", ".devcontainer/README.md", "CONTRIBUTING.md"):
        text = Path(relative).read_text()
        assert "mypy" in text, relative
        assert "bandit -r custom_components/teamspeak" in text, relative

    assert "2026.12.4" in Path(".devcontainer/README.md").read_text()
    assert "2026.12.4" in Path("README.md").read_text()
    assert "2026.11.0" not in Path(".devcontainer/README.md").read_text()
    assert "mypy" in Path(".devcontainer/setup.sh").read_text()

    tasks = json.loads(Path(".vscode/tasks.json").read_text())["tasks"]
    commands = "\n".join(task["command"] for task in tasks)
    assert "mypy" in commands
    assert "bandit -r custom_components/teamspeak" in commands

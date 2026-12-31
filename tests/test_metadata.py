"""Tests for user-facing metadata and documentation links."""

from __future__ import annotations

import json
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

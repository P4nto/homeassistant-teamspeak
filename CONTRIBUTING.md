# Contribution guidelines

Contributing to this project should be as easy and transparent as possible, whether it's:

- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features

## GitLab is used for development

GitLab hosts the code, merge requests and internal planning. Public bug
reports and feature requests use GitHub issues. `master` and every release are
mirrored to [GitHub](https://github.com/P4nto/homeassistant-teamspeak) for the
Home Assistant Marketplace (formerly HACS).

Merge requests are the best way to propose changes to the codebase.

1. Fork the repo and create your branch from `master`.
2. If you've changed something, update the documentation.
3. Make sure your code lints and the tests pass.
4. Open a merge request!

## Development checks

The project uses [Ruff](https://docs.astral.sh/ruff/), mypy, Bandit and
[pytest-homeassistant](https://github.com/home-assistant/core/tree/dev/packages/pytest-homeassistant).
Install the pinned tools with `pip install -r requirements-dev.txt`; that file
is the single source of tool versions for local development and GitLab CI.

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/bandit -r custom_components/teamspeak
.venv/bin/pytest
```

The GitLab pipeline runs the same checks plus Hassfest (`2026.12.4` pinned, plus
an informative `hassfest-latest` job). It also runs `pip-audit` with
`allow_failure: true` because Home Assistant core pins dependencies such as
`orjson` and `pillow` with known advisories and no core-compatible fixed
release; do not override Home Assistant's core pins to silence `pip-audit`.

## Release process

Releases are built by GitLab CI and mirrored to GitHub for the Marketplace.
Tags use the plain format `X.Y.Z` and must match
`custom_components/teamspeak/manifest.json` exactly. The old `v`-prefixed tags
are historical; the obsolete `v0.5.2` tag was removed.

1. Bump `version` in `custom_components/teamspeak/manifest.json` on a feature
   branch and merge it into `master`.
2. Create an annotated tag **on the merge commit that contains the version
   bump** and push it:

   ```bash
   git tag -a 0.5.3 -m "Teamspeak 3 Server 0.5.3"
   git push origin 0.5.3
   ```

3. Protect the tag in GitLab **before starting the pipeline**. `GITHUB_TOKEN` is
   a protected CI variable and is only available on protected refs. If the
   pipeline was already started, start a new pipeline for the tag after
   protecting it; retrying the old pipeline will not inject the token.
4. The tag pipeline checks the tag, manifest and release variables, creates the
   GitLab release with the integration archive and mirrors the tag and release
   to GitHub.

`check-version` fails if the tag and `manifest.json` differ. `release-preflight`
fails if the release variables are missing or the token is unavailable because
the tag was not protected. Never tag a commit before its version bump is merged.

## Any contributions you make will be under the MIT Software License

In short, when you submit code changes, your submissions are understood to be under the same [MIT License](http://choosealicense.com/licenses/mit/) that covers the project. Feel free to contact the maintainers if that's a concern.

## Report bugs using GitHub issues

GitHub issues are used to track public bugs.
Report a bug by [opening a new issue](https://github.com/P4nto/homeassistant-teamspeak/issues); it's that easy!

## Write bug reports with detail, background, and sample code

**Great Bug Reports** tend to have:

- A quick summary and/or background
- Steps to reproduce
  - Be specific!
  - Give sample code if you can.
- What you expected would happen
- What actually happens
- Notes (possibly including why you think this might be happening, or stuff you tried that didn't work)

People *love* thorough bug reports. I'm not even kidding.

## License

By contributing, you agree that your contributions will be licensed under its MIT License.

# Contributing

claude-hybrid-memory is a personal, single-maintainer project built for one
person's Claude Code setup. It's open source in case the approach helps someone,
but it isn't trying to become a general-purpose product. So:

- **Bug reports and ideas are welcome** via [issues](https://github.com/mjnitz02/claude-hybrid-memory/issues).
- **PRs may be declined** if they don't fit the design, even when they're well
  made. Open an issue first for anything non-trivial.

## Design

[`docs/design.md`](../docs/design.md) explains the model and the alternatives
already rejected; [`docs/format-spec.md`](../docs/format-spec.md) is the format
`mem` enforces. Read the "Two rules worth knowing" section of
[`docs/overview.md`](../docs/overview.md) before changing anything.

## Development

Everything runs through [Task](https://taskfile.dev) (`Taskfile.yml`); `task` alone
lists the targets. Task is pinned in the dev dependencies, so `uv run task <name>` always
works; `uv tool install go-task-bin` puts a bare `task` on your PATH.

```sh
task sync    # dev environment from uv.lock
task hooks   # git hooks (prek): lint + secret scan on commit
task check   # what CI runs
```

Every merge to `main` is released as the next patch version, numbered from the git
tags, so an ordinary PR never touches a version. A PR that adds something large runs
`task bump-minor` (or `task bump-major` for a breaking change) so the release after it
starts a new series. The plugin manifests stay without a `version`: see
[`docs/setup.md`](../docs/setup.md), "The plugin".

Tests use synthetic fixture stores only. Never put real memory content in this
repo: memories are machine-local by design.

## License

By contributing, you agree your contributions are licensed under the
[MIT License](../LICENSE).

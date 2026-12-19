# Getting Help with DarkOS

## Read the documentation first

- [README.md](README.md): what DarkOS is, install, and quick start.
- [docs/HOW_TO_USE.md](docs/HOW_TO_USE.md): the command-line reference and
  operating guide.
- [docs/MAKE.md](docs/MAKE.md): the `darkos make` and `darkos build` pipeline.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the subsystems fit together.

Run `darkos --help` or `darkos <command> --help` for the options of any command.
`uv run darkos doctor` (run from a checkout) reports the state of the local
environment.

## Where to ask

| You want to... | Go to |
|---|---|
| Report a reproducible bug | [Bug report form](https://github.com/darkoperatingsystem/darkos/issues/new?template=bug-report.yml) |
| Request a feature or change | [Feature request form](https://github.com/darkoperatingsystem/darkos/issues/new?template=feature-request.yml) |
| Fix or improve the documentation | [Documentation form](https://github.com/darkoperatingsystem/darkos/issues/new?template=docs-report.yml) |
| Report a security vulnerability | [SECURITY.md](SECURITY.md). Use private reporting, never a public issue. |
| Contribute code | [CONTRIBUTING.md](CONTRIBUTING.md) |

When you ask for help, include the DarkOS version or commit, your operating
system, the exact command you ran, and the relevant output. Remove secrets,
tokens, and personal paths before you paste anything.

## Response expectations

DarkOS is maintained on a best-effort basis by a small team. Issues are triaged
when a maintainer has time, and no response time is guaranteed. Security reports
follow the timeline in [SECURITY.md](SECURITY.md).

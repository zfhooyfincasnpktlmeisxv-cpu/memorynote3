# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-06-08

### Added

- Core memory engine with three layers: `reference`, `personal`, `derived_rule`
- Generic decision engine: derived-rule matching and `candidates` scoring
- Context store for external state via ZMQ / HTTP
- PyQt6 desktop UI for CRUD, import, decision panel, rule induction
- ZeroMQ server (REP/PUB on 8775/8776) and optional HTTP API (8777)
- CLI headless server: `python cli.py serve`
- Documentation, examples, and CI test workflow
- MIT license

### Notes

- First public release. Not a chat AI or cloud sync product.
- User data lives in `data/memories.json` (gitignored).

[0.1.0]: https://github.com/weiguang/memorynote3/releases/tag/v0.1.0

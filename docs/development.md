# Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m tools.generate
.venv/bin/pytest -n auto --dist=worksteal --cov=retrochipmap --cov-fail-under=86
cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test
```

`tools/generate.py` writes `retrochipmap/MACHINE.py` and `src/MACHINE.rs` from the TOML files,
and the `zmachine` modules from `data/zmachine.toml`. Run it after changing them; the tests refuse
stale modules. A new machine also needs its module in `src/lib.rs`.
`python -m tools.zstories PATH...` checks the Z-machine format against story files.

CI runs the same checks in Docker. To release, set the version in `pyproject.toml`, `Cargo.toml`
and `Cargo.lock`, then publish a GitHub release tagged `vVERSION`. The tag publishes the Python
package to PyPI and is what Rust users pin.

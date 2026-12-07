# Changelog

## 0.1.1

### Added
- `optimize --in-place` rewrites the input file and saves the original as `FILE.bak`. It refuses to run if `FILE.bak` already exists, and it leaves the file alone when there is nothing to save.
- `--out` and `--in-place` cannot be combined.
- 14 CLI tests in `tests/test_cli.py`.

### Changed
- The optimized file keeps the shape of its input. A `{"tools": [...]}` envelope stays an envelope. Before, `--out` wrote a bare array.
- A missing or invalid input file now prints an `error:` line and exits with code 1.
- Output files are written through a temporary file, so a failed write leaves the target intact.

### Fixed
- The README and DESIGN.md described `--in-place`, but the CLI did not implement it.

## 0.1.0

- Initial release: `measure`, `diagnose` and `optimize` (trim descriptions, collapse whitespace, prune redundant schema keys).

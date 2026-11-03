"""CLI entry point for one (model, task, arm) experiment cell."""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and dispatch to sensorllm.runner.run_experiment."""
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())

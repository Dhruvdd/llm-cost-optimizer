"""Command-line interface for LLM Cost Optimizer.

Provides:
    llm-optimizer serve     # run the analytics API + dashboard
    llm-optimizer seed       # load demo data so the dashboard has something to show
    llm-optimizer version    # print the installed version

``serve`` and ``seed`` operate on the backend, which lives in the project
repository. Run them from a checkout of the repo (or inside the Docker image).
"""

import argparse
import os
import sys

from . import __version__


def _ensure_repo_on_path() -> None:
    """Make the backend (``api``/``scripts``) importable from the current dir."""
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.insert(0, cwd)


def _serve(args: argparse.Namespace) -> int:
    _ensure_repo_on_path()
    try:
        import uvicorn
    except ImportError:
        print("uvicorn is not installed. Install the server extras:\n"
              "    pip install 'llm-cost-optimizer[server]'", file=sys.stderr)
        return 1

    try:
        import api.app.main  # noqa: F401  (validate the backend is importable)
    except ImportError:
        print("Could not import the backend ('api' package).\n"
              "Run this from the project repository root, e.g.:\n"
              "    git clone https://github.com/Dhruvdd/llm-cost-optimizer\n"
              "    cd llm-cost-optimizer && llm-optimizer serve",
              file=sys.stderr)
        return 1

    print(f"Starting LLM Cost Optimizer on http://{args.host}:{args.port}  "
          f"(dashboard at /, docs at /docs)")
    uvicorn.run("api.app.main:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def _seed(args: argparse.Namespace) -> int:
    _ensure_repo_on_path()
    try:
        from scripts.seed_demo_data import seed
    except ImportError:
        print("Could not import the seed script. Run from the project repo root.",
              file=sys.stderr)
        return 1
    seed(count=args.count, fresh=not args.append)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="llm-optimizer",
                                     description="Monitor and optimize LLM API costs.")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Run the analytics API + dashboard")
    p_serve.add_argument("--host", default=os.getenv("API_HOST", "0.0.0.0"))
    p_serve.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "8000")))
    p_serve.add_argument("--reload", action="store_true", help="Auto-reload on code changes")
    p_serve.set_defaults(func=_serve)

    p_seed = sub.add_parser("seed", help="Load demo data into the database")
    p_seed.add_argument("--count", type=int, default=800, help="Number of demo calls to create")
    p_seed.add_argument("--append", action="store_true", help="Keep existing data (default wipes)")
    p_seed.set_defaults(func=_seed)

    p_ver = sub.add_parser("version", help="Print the version")
    p_ver.set_defaults(func=lambda a: (print(__version__), 0)[1])

    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

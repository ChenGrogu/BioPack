"""Allow explicit UTF-8 Python invocation on Windows and Linux."""
from biopack.cli import main

if __name__ == '__main__':
    raise SystemExit(main())

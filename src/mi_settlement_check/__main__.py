"""python -m mi_settlement_check 入口：转交 CLI，不抛 traceback。"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

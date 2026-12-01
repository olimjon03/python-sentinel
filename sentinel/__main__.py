"""Run with: python -m sentinel https://your-website.example --json"""
import argparse
import json
import sqlite3
import sys
from .checker import check_url
from .history import save_result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check one website without retries.")
    parser.add_argument("url", help="HTTP or HTTPS address you are authorized to monitor")
    parser.add_argument("--timeout", type=float, default=10, help="Seconds, maximum 60")
    parser.add_argument("--json", action="store_true", help="Print structured results")
    parser.add_argument("--save", action="store_true", help="Append result to this project's .sentinel/history.sqlite3")
    args = parser.parse_args(argv)
    try:
        result = check_url(args.url, timeout=args.timeout)
    except ValueError as exc:
        parser.error(str(exc))
    if args.save:
        try:
            save_result(result)
        except (OSError, sqlite3.Error):
            print("History could not be saved; the check was not retried. Check local disk access and space.", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False))
    else:
        state = "UP" if result.healthy else "DOWN"
        detail = result.error or str(result.status_code)
        print(f"{state} {result.url} | {detail} | {result.response_ms:.2f} ms")
    return 0 if result.healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())

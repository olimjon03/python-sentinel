"""Run with: python -m sentinel https://your-website.example --json"""
import argparse
import json
import sqlite3
import sys
from .checker import check_url
from .history import read_history, save_result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check one website without retries.")
    parser.add_argument("url", nargs="?", help="HTTP or HTTPS address you are authorized to monitor")
    parser.add_argument("--timeout", type=float, default=10, help="Seconds, maximum 60")
    parser.add_argument("--json", action="store_true", help="Print structured results")
    parser.add_argument("--save", action="store_true", help="Append result to this project's .sentinel/history.sqlite3")
    parser.add_argument("--history", action="store_true", help="Read saved checks without making network requests")
    parser.add_argument("--limit", type=int, default=None, help="History rows, 1–100 (default 20)")
    args = parser.parse_args(argv)
    if args.history:
        if args.url or args.save:
            parser.error("--history cannot be combined with a URL or --save.")
        try:
            rows = read_history(limit=args.limit if args.limit is not None else 20)
        except ValueError as exc:
            parser.error(str(exc))
        except (OSError, sqlite3.Error):
            print("History could not be read. Check local database access and format.", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(rows, ensure_ascii=False))
        elif not rows:
            print("No saved checks yet. Run a check with --save to start local history.")
        else:
            for row in rows:
                state = "UP" if row["healthy"] else "DOWN"
                detail = row["error"] or str(row["status_code"])
                print(f"{row['checked_at']} | {state} {row['url']} | {detail} | {row['response_ms']:.2f} ms")
        return 0
    if not args.url:
        parser.error("Provide a URL, or use --history to read saved checks.")
    if args.limit is not None:
        parser.error("--limit is only available with --history.")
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

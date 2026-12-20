"""Run with: python -m sentinel https://your-website.example --json"""
import argparse
import json
import sqlite3
import sys
from .checker import check_url
from .history import read_history, save_result
from .dashboard import serve_dashboard


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check one website without retries.")
    parser.add_argument("url", nargs="?", help="HTTP or HTTPS address you are authorized to monitor")
    parser.add_argument("--timeout", type=float, help="Seconds, maximum 60 (default 10)")
    parser.add_argument("--json", action="store_true", help="Print structured results")
    parser.add_argument("--save", action="store_true", help="Append result to this project's .sentinel/history.sqlite3")
    parser.add_argument("--history", action="store_true", help="Read saved checks without making network requests")
    parser.add_argument("--summary", action="store_true", help="Summarize selected history rows (requires --history)")
    parser.add_argument("--status", choices=("up", "down"), help="Only show matching saved checks (requires --history)")
    parser.add_argument("--target", help="Only show history for this exact URL, ignoring query and fragment (requires --history)")
    parser.add_argument("--limit", type=int, default=None, help="History rows, 1–100 (default 20)")
    parser.add_argument("--dashboard", action="store_true", help="Serve a read-only local history dashboard on 127.0.0.1")
    parser.add_argument("--port", type=int, default=None, help="Dashboard port (default 8765; only with --dashboard)")
    args = parser.parse_args(argv)
    if args.summary and not args.history:
        parser.error("--summary is only available with --history.")
    if (args.history or args.dashboard) and args.timeout is not None:
        parser.error("--timeout is only available for a URL check.")
    if args.status is not None and not args.history:
        parser.error("--status is only available with --history.")
    if args.target is not None and not args.history:
        parser.error("--target is only available with --history.")
    if args.dashboard:
        if args.url is not None or args.save or args.history or args.limit is not None or args.json:
            parser.error("--dashboard cannot be combined with a URL or other output options.")
        try:
            serve_dashboard(args.port if args.port is not None else 8765)
        except ValueError as exc:
            parser.error(str(exc))
        except OSError:
            print("Dashboard could not start. Check whether the local port is available.", file=sys.stderr)
            return 2
        return 0
    if args.port is not None:
        parser.error("--port is only available with --dashboard.")
    if args.history:
        if args.url is not None or args.save:
            parser.error("--history cannot be combined with a URL or --save.")
        try:
            healthy = None if args.status is None else args.status == 'up'
            rows = read_history(limit=args.limit if args.limit is not None else 20, healthy=healthy, target=args.target)
        except ValueError as exc:
            parser.error(str(exc))
        except (OSError, sqlite3.Error):
            print("History could not be read. Check local database access and format.", file=sys.stderr)
            return 2
        if args.summary:
            total = len(rows)
            up = sum(row["healthy"] for row in rows)
            rate = round(100 * up / total, 2) if total else None
            if args.json:
                print(json.dumps({"total": total, "up": up, "down": total - up, "up_percent": rate}))
            elif total:
                print(f"{total} selected | {up} UP | {total - up} DOWN | {rate:.2f}% UP")
            else:
                print("No saved checks match the selection.")
        elif args.json:
            print(json.dumps(rows, ensure_ascii=False))
        elif not rows:
            if args.target is not None:
                print("No saved checks match the selected target and filters.")
            elif args.status is not None:
                print(f"No saved checks match status {args.status.upper()}.")
            else:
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
        result = check_url(args.url, timeout=10 if args.timeout is None else args.timeout)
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

"""Run with: python -m sentinel https://your-website.example --json"""
import argparse
import json
from .checker import check_url


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check one website without retries.")
    parser.add_argument("url", help="HTTP or HTTPS address you are authorized to monitor")
    parser.add_argument("--timeout", type=float, default=10, help="Seconds, maximum 60")
    parser.add_argument("--json", action="store_true", help="Print structured results")
    args = parser.parse_args(argv)
    try:
        result = check_url(args.url, timeout=args.timeout)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False))
    else:
        state = "UP" if result.healthy else "DOWN"
        detail = result.error or str(result.status_code)
        print(f"{state} {result.url} | {detail} | {result.response_ms:.2f} ms")
    return 0 if result.healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())

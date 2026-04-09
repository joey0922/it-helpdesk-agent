from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.services.data_repository import DataRepository


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description="CLI skills for the IT helpdesk agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    kb_parser = subparsers.add_parser("search-kb")
    kb_parser.add_argument("--query", required=True)

    status_parser = subparsers.add_parser("get-status")
    status_parser.add_argument("--query", required=True)

    user_parser = subparsers.add_parser("get-user")
    user_parser.add_argument("--user-id", required=True)

    history_parser = subparsers.add_parser("search-history")
    history_parser.add_argument("--query", required=True)

    policy_parser = subparsers.add_parser("get-policy")
    policy_parser.add_argument("--issue-type", required=True)

    args = parser.parse_args()
    repository = DataRepository(PROJECT_ROOT)

    if args.command == "search-kb":
        print(json.dumps(repository.search_knowledge_base(args.query), ensure_ascii=False))
    elif args.command == "get-status":
        print(json.dumps(repository.get_system_status(args.query), ensure_ascii=False))
    elif args.command == "get-user":
        print(json.dumps(repository.get_user(args.user_id), ensure_ascii=False))
    elif args.command == "search-history":
        print(json.dumps(repository.search_history(args.query), ensure_ascii=False))
    elif args.command == "get-policy":
        print(json.dumps(repository.get_policy(args.issue_type), ensure_ascii=False))


if __name__ == "__main__":
    main()

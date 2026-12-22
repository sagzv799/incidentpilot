
import argparse
import asyncio
import json

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

from app.config import get_settings
from app.runtime import create_investigation_graph


def thread_config(incident_id: str):
    return {
        "configurable": {
            "thread_id": incident_id
        }
    }


def print_result(result):
    if "__interrupt__" in result:
        for item in result["__interrupt__"]:
            print("\nAPPROVAL REQUIRED")
            print(json.dumps(
                item.value,
                indent=2,
                default=str
            ))
    else:
        print(json.dumps(
            result,
            indent=2,
            default=str
        ))


async def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(
        dest="command",
        required=True
    )

    start = commands.add_parser("start")
    start.add_argument("incident_id")
    start.add_argument("service_name")

    status = commands.add_parser("status")
    status.add_argument("incident_id")

    resume = commands.add_parser("resume")
    resume.add_argument("incident_id")

    decision_group = resume.add_mutually_exclusive_group(
        required=True
    )
    decision_group.add_argument(
        "--approve",
        action="store_true"
    )
    decision_group.add_argument(
        "--reject",
        action="store_true"
    )

    resume.add_argument(
        "--reviewer",
        required=True
    )
    resume.add_argument(
        "--reason",
        required=True
    )

    args = parser.parse_args()

    settings = get_settings()
    db_url = settings.require_database_url()

    async with AsyncPostgresSaver.from_conn_string(
        db_url
    ) as checkpointer:

        # Development bootstrap.
        # In production, run migrations separately.
        await checkpointer.setup()

        graph = await create_investigation_graph(
            settings, checkpointer, enable_approval=True
        )

        config = thread_config(args.incident_id)

        if args.command == "start":
            existing = await graph.aget_state(config)

            if existing.values:
                raise SystemExit(
                    "This incident already has saved state. "
                    "Use status or resume."
                )

            initial_state = {
                "incident_id": args.incident_id,
                "service_name": args.service_name,
                "findings": [],
                "rounds": 0,
                "status": "new",
            }

            result = await graph.ainvoke(
                initial_state,
                config=config
            )

            print_result(result)

        elif args.command == "status":
            snapshot = await graph.aget_state(config)

            if not snapshot.values:
                print("Incident not found.")
                return

            print("Current state:")
            print(json.dumps(
                snapshot.values,
                indent=2,
                default=str
            ))

            print("\nNext nodes:", snapshot.next)

            for task in snapshot.tasks:
                for pending in task.interrupts:
                    print("\nPending approval:")
                    print(json.dumps(
                        pending.value,
                        indent=2,
                        default=str
                    ))

        elif args.command == "resume":
            snapshot = await graph.aget_state(config)

            if not snapshot.values:
                raise SystemExit(
                    "Incident not found."
                )

            pending_interrupts = [
                item
                for task in snapshot.tasks
                for item in task.interrupts
            ]

            if not pending_interrupts:
                raise SystemExit(
                    "Incident is not waiting for approval."
                )

            decision = {
                "approved": args.approve,
                "reviewer": args.reviewer,
                "reason": args.reason,
            }

            result = await graph.ainvoke(
                Command(resume=decision),
                config=config
            )

            print_result(result)


if __name__ == "__main__":
    asyncio.run(main())

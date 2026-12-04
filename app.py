"""
Sunrise Hostel Concierge - chat in the terminal as the logged-in guest (room 305).

    python app.py            # trace saved as traces/chat-<time>.md
    python app.py R3         # trace saved as traces/R3-<time>.md

Type 'quit' to exit.
"""
import asyncio
import json
import sys

from concierge.session import ConciergeSession


def ask_approval(pending: list[dict]) -> bool:
    print("\n" + "=" * 60)
    print("  APPROVAL NEEDED - nothing has happened yet")
    for action in pending:
        print(f"  Action : {action['name']}")
        print(f"  Details: {json.dumps(action['args'], indent=2)}")
    print("=" * 60)
    while True:
        answer = input("Approve? (yes/no): ").strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please type yes or no.")


async def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "chat"
    session = ConciergeSession(name)
    await session.start()
    print("\nWelcome to Sunrise Hostel! You are logged in (room 305). Type 'quit' to exit.")

    while True:
        text = input("\nYou: ").strip()
        if not text:
            continue
        if text.lower() in {"quit", "exit"}:
            break
        try:
            turn = await session.send(text)
            # An approval inside a specialist pauses the whole conversation here.
            while turn.approval:
                approved = ask_approval(turn.approval)
                turn = await session.decide(approved, turn.approval)
        except Exception as e:  # e.g. network / API errors: report, don't crash
            print(f"\n[Error] Something went wrong: {e}")
            continue

    print(f"\nTrace saved to {session.trace_path}")


if __name__ == "__main__":
    asyncio.run(main())
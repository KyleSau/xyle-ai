"""ExileAi command-line interface."""

from __future__ import annotations

import argparse

from exile_ai.config import load_config
from exile_ai.guards import assert_rail_guards_removed
from exile_ai.inference import load_exile_model
from exile_ai.session import ChatSession


def chat_main() -> None:
    parser = argparse.ArgumentParser(description="Chat with ExileAi")
    parser.add_argument("message", nargs="?", help="Single message (omit for interactive mode)")
    parser.add_argument("-i", "--interactive", action="store_true", help="Interactive chat loop")
    parser.add_argument("--lora", type=str, default=None, help="Path to LoRA adapter directory")
    args = parser.parse_args()

    assert_rail_guards_removed()
    config = load_config()
    print(f"Loading {config.model.name} ({config.model.id})...")

    exile = load_exile_model()
    if args.lora:
        from peft import PeftModel

        exile.model = PeftModel.from_pretrained(exile.model, args.lora)
        print(f"Loaded LoRA adapter: {args.lora}")

    session = ChatSession.from_model(exile, name=config.model.name)

    if args.interactive or not args.message:
        print(f"\n{config.model.name} ready. Type 'quit' to exit, 'clear' to reset history.\n")
        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not user_input:
                continue
            if user_input.lower() in {"quit", "exit", "q"}:
                break
            if user_input.lower() == "clear":
                session.clear()
                print(f"{config.model.name}: Conversation history cleared.\n")
                continue
            response = session.send(user_input)
            print(f"\n{config.model.name}: {response}\n")
        return

    print(session.send(args.message))


if __name__ == "__main__":
    chat_main()

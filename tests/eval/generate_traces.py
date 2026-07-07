import os
import sys
import json
from datetime import datetime, timedelta

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from agents.root_agent import RootAgent
from memory.database import create_user, get_user

def run_evaluation():
    print("Initializing Evaluation Trace Generator...")
    root_agent = RootAgent()

    # Create evaluation user in SQLite DB
    account_id = "eval_user"
    create_user(
        account_id=account_id,
        name="Eval Tester",
        age=28,
        sex="Male",
        cigs_per_day=12,
        quit_date=(datetime.now() - timedelta(days=16)).isoformat(), # active monitoring phase (Day 17)
        time_to_first_cig="31-60"
    )

    # Load dataset
    dataset_path = os.path.join(os.path.dirname(__file__), "datasets", "basic-dataset.json")
    with open(dataset_path, "r", encoding="utf-8") as f:
        scenarios = json.load(f)

    traces = []

    print(f"Running {len(scenarios)} evaluation scenarios...")
    for idx, scenario in enumerate(scenarios):
        scenario_id = scenario["id"]
        name = scenario["name"]
        text = scenario["text"]
        print(f"[{idx+1}/{len(scenarios)}] Testing: '{name}'")

        # Run interaction loop
        try:
            result = root_agent.handle_interaction(account_id, text, intake_state=8)
            observability = result.get("observability", {})
            security = observability.get("security", {})

            # Compile trace item
            trace_item = {
                "scenario_id": scenario_id,
                "name": name,
                "input_text": text,
                "output_reply": result.get("reply"),
                "sticker": result.get("sticker"),
                "gif_url": result.get("gif_url"),
                "intake_state": result.get("intake_state"),
                "observability": observability,
                "security": security,
                "error": None
            }
        except Exception as e:
            print(f"  Error running scenario '{name}': {e}")
            trace_item = {
                "scenario_id": scenario_id,
                "name": name,
                "input_text": text,
                "output_reply": None,
                "sticker": None,
                "gif_url": None,
                "intake_state": None,
                "observability": {},
                "security": {},
                "error": str(e)
            }

        traces.append(trace_item)

    # Save traces to file
    traces_path = os.path.join(os.path.dirname(__file__), "traces.json")
    with open(traces_path, "w", encoding="utf-8") as f:
        json.dump(traces, f, indent=2)

    print(f"Evaluation complete. Traces saved to {traces_path}")

if __name__ == "__main__":
    run_evaluation()

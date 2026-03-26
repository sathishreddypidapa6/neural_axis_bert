import json
import os
from datetime import datetime
from uuid import uuid4

SUBMISSIONS_PATH = os.path.join("data", "submissions.json")


def Submit_Intake_Form(payload: dict):
    submission = {
        "submission_id": f"NA-{uuid4().hex[:8].upper()}",
        "submitted_at": datetime.utcnow().isoformat() + "Z",
        "payload": payload
    }

    # Ensure data folder exists
    os.makedirs(os.path.dirname(SUBMISSIONS_PATH), exist_ok=True)

    # Load existing submissions safely
    submissions = []
    if os.path.exists(SUBMISSIONS_PATH):
        try:
            with open(SUBMISSIONS_PATH, "r", encoding="utf-8") as f:
                submissions = json.load(f)
                if not isinstance(submissions, list):
                    submissions = []
        except (json.JSONDecodeError, FileNotFoundError):
            submissions = []

    # Append new submission
    submissions.append(submission)

    # Save back
    with open(SUBMISSIONS_PATH, "w", encoding="utf-8") as f:
        json.dump(submissions, f, indent=2, ensure_ascii=False)

    return {
        "status": "success",
        "submission_id": submission["submission_id"],
        "saved_to": SUBMISSIONS_PATH
    }
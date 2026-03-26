import re
from difflib import get_close_matches

import streamlit as st

from prompts.extraction_prompt import EXTRACTION_PROMPT_TEMPLATE
from tools.knowledge_base import load_kb
from tools.intake_submit import Submit_Intake_Form
from schemas.intake_schema import IntakePayload
from utils.validators import service_exists
from utils.transcript import append_turn, transcript_to_text
from utils.security import detect_injection, SECURITY_REFUSAL


# ---------------------------
# Constants
# ---------------------------
REQUIRED_FIELDS = ["client_name", "contact_email", "service_requested", "budget_estimate"]


# ---------------------------
# Helpers
# ---------------------------
def get_services():
    kb = load_kb()
    return kb.get("services", [])


def get_service_names():
    return [s.get("name", "").strip() for s in get_services() if s.get("name")]


def find_service_by_name(service_name: str):
    if not service_name:
        return None
    for service in get_services():
        if service.get("name", "").strip().lower() == service_name.strip().lower():
            return service
    return None


def suggest_services(user_text: str, limit: int = 3):
    service_names = get_service_names()
    return get_close_matches(user_text, service_names, n=limit, cutoff=0.2)


def format_budget(value):
    if value is None:
        return "N/A"
    try:
        return f"${value:,.0f}"
    except Exception:
        return f"${value}"


def format_budget_plain(value):
    if value is None:
        return "N/A"
    try:
        return f"{value:,.0f} USD"
    except Exception:
        return f"{value} USD"


# ---------------------------
# Extraction (improved mock)
# ---------------------------
def call_extraction_model(prompt: str) -> dict:
    text = prompt
    lower_text = text.lower()

    # ---------------------------
    # Email
    # ---------------------------
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", text)
    email = email_match.group(0) if email_match else None
    if email:
        email = email.rstrip(".,;:!?)]}\"'")

    # ---------------------------
    # Budget
    # Supports:
    # - Budget is 20000
    # - budget 20,000
    # - $20000
    # ---------------------------
    budget = None

    budget_patterns = [
        r"(?:budget(?:\s+is)?|my budget(?:\s+is)?)\s*\$?\s*([\d,]+(?:\.\d+)?)",
        r"\$\s*([\d,]+(?:\.\d+)?)"
    ]

    for pattern in budget_patterns:
        match = re.search(pattern, lower_text)
        if match:
            try:
                budget = float(match.group(1).replace(",", ""))
                break
            except ValueError:
                pass

    # Fallback generic number if budget not found
    if budget is None:
        generic_budget_match = re.search(r"\b\d{3,7}(?:,\d{3})*(?:\.\d+)?\b", text)
        if generic_budget_match:
            try:
                budget = float(generic_budget_match.group(0).replace(",", ""))
            except ValueError:
                budget = None

    # ---------------------------
    # Name
    # Supports:
    # - My name is Marcus Bell
    # - I am Marcus Bell
    # - Name's Marcus Bell
    # ---------------------------
    name = None
    name_patterns = [
        r"(?:my name is)\s+([A-Za-z][A-Za-z\s'-]{1,60}?)(?=\.|,|!|\?| i want| looking for| need| my email| budget|$)",
        r"(?:i am)\s+([A-Za-z][A-Za-z\s'-]{1,60}?)(?=\.|,|!|\?| i want| looking for| need| my email| budget|$)",
        r"(?:name['’]s)\s+([A-Za-z][A-Za-z\s'-]{1,60}?)(?=\.|,|!|\?| i want| looking for| need| my email| budget|$)",
    ]

    for pattern in name_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            name = match.group(1).strip().title()
            break

    # ---------------------------
    # Service extraction
    # Exact -> phrase fuzzy -> partial keyword overlap -> full text fuzzy
    # ---------------------------
    service = None
    service_names = get_service_names()

    # 1) Exact contains
    for service_name in service_names:
        if service_name.lower() in lower_text:
            service = service_name
            break

    # 2) Extract likely requested phrase after intent words and fuzzy match
    if not service:
        intent_match = re.search(
            r"(?:i want|looking for|need)\s+([A-Za-z\s'-]{3,80}?)(?=\.|,|!|\?| my email| budget|$)",
            text,
            flags=re.IGNORECASE
        )
        if intent_match:
            requested_phrase = intent_match.group(1).strip()

            fuzzy_phrase = get_close_matches(
                requested_phrase,
                service_names,
                n=1,
                cutoff=0.45
            )
            if fuzzy_phrase:
                service = fuzzy_phrase[0]

    # 3) Partial keyword overlap scoring
    if not service:
        best_score = 0
        best_service = None

        user_words = set(re.findall(r"[a-zA-Z]+", lower_text))

        for service_name in service_names:
            service_words = set(re.findall(r"[a-zA-Z]+", service_name.lower()))
            overlap = user_words.intersection(service_words)
            score = len(overlap)

            # Small bonuses for important domain words
            if "data" in overlap:
                score += 1
            if "build" in overlap:
                score += 1
            if "pipeline" in overlap or "pipe" in user_words:
                score += 1
            if "rag" in overlap:
                score += 1
            if "ai" in overlap:
                score += 1
            if "support" in overlap:
                score += 1
            if "sales" in overlap:
                score += 1
            if "copilot" in overlap:
                score += 1

            if score > best_score:
                best_score = score
                best_service = service_name

        if best_score >= 3:
            service = best_service

    # 4) Full text fuzzy fallback
    if not service:
        fuzzy_full = get_close_matches(text, service_names, n=1, cutoff=0.25)
        if fuzzy_full:
            service = fuzzy_full[0]

    return {
        "client_name": name,
        "contact_email": email,
        "service_requested": service,
        "budget_estimate": budget,
        "notes": ""
    }


# ---------------------------
# Validation
# ---------------------------
def validate_payload(payload: dict):
    for field in REQUIRED_FIELDS:
        if payload.get(field) is None:
            return False, f"Missing required field: {field}"

    if not service_exists(payload["service_requested"]):
        return False, "Invalid service_requested (not in knowledge base)"

    try:
        IntakePayload(**payload)
    except Exception as e:
        return False, str(e)

    return True, "Valid payload"


# ---------------------------
# Budget advisory (plain text only)
# ---------------------------
def get_budget_advisory(service_name: str, budget: float):
    service = find_service_by_name(service_name)
    if not service or budget is None:
        return None

    budget_range = service.get("budget_range_usd", [])
    if not isinstance(budget_range, list) or len(budget_range) != 2:
        return None

    min_budget, max_budget = budget_range

    service_label = service_name
    budget_str = format_budget_plain(budget)
    min_str = format_budget_plain(min_budget)
    max_str = format_budget_plain(max_budget)

    if budget < min_budget:
        return (
            f"Your budget {budget_str} is below the typical range for "
            f"{service_label} ({min_str} - {max_str}). "
            f"We can still review your request."
        )

    if budget > max_budget:
        return (
            f"Your budget {budget_str} is above the typical range for "
            f"{service_label} ({min_str} - {max_str}). "
            f"This may indicate expanded scope, which is okay."
        )

    return (
        f"Your budget {budget_str} is within the typical range for "
        f"{service_label} ({min_str} - {max_str})."
    )


# ---------------------------
# Extraction runner
# ---------------------------
def run_extraction(transcript: list):
    transcript_text = transcript_to_text(transcript)
    prompt = EXTRACTION_PROMPT_TEMPLATE.format(transcript=transcript_text)
    return call_extraction_model(prompt)


# ---------------------------
# Build missing-field response
# ---------------------------
def build_missing_fields_response(extracted: dict):
    missing = [f for f in REQUIRED_FIELDS if extracted.get(f) is None]

    if not missing:
        return None

    friendly_labels = {
        "client_name": "your name",
        "contact_email": "your email address",
        "service_requested": "the service you want",
        "budget_estimate": "your budget"
    }

    readable_missing = [friendly_labels[m] for m in missing]

    assistant_reply = (
        "Thanks for sharing that. To continue your Neural Axis intake, "
        f"I still need: {', '.join(readable_missing)}."
    )

    if "service_requested" in missing:
        services = get_service_names()
        assistant_reply += "\n\nAvailable services:\n- " + "\n- ".join(services)

    return assistant_reply


# ---------------------------
# Process user message
# ---------------------------
def process_user_message(transcript: list, user_input: str):
    # Security check
    if detect_injection(user_input):
        assistant_reply = SECURITY_REFUSAL
        append_turn(transcript, "user", user_input)
        append_turn(transcript, "assistant", assistant_reply)
        return {
            "status": "blocked",
            "assistant_reply": assistant_reply,
            "submitted": False
        }

    # Append user turn ONCE
    append_turn(transcript, "user", user_input)

    # Extract from transcript
    extracted = run_extraction(transcript)

    # Ask for only missing fields
    missing_response = build_missing_fields_response(extracted)
    if missing_response:
        append_turn(transcript, "assistant", missing_response)
        return {
            "status": "collecting",
            "assistant_reply": missing_response,
            "submitted": False,
            "extracted_so_far": extracted
        }

    # Validate after required fields exist
    is_valid, validation_message = validate_payload(extracted)

    if not is_valid:
        if extracted.get("service_requested") and not service_exists(extracted["service_requested"]):
            suggestions = suggest_services(extracted["service_requested"])

            assistant_reply = (
                "I found your details, but the requested service doesn't match our current catalog.\n\n"
                f"Detected service: {extracted['service_requested']}"
            )

            if suggestions:
                assistant_reply += "\n\nDid you mean one of these?\n- " + "\n- ".join(suggestions)
            else:
                assistant_reply += "\n\nAvailable services:\n- " + "\n- ".join(get_service_names())
        else:
            assistant_reply = (
                "I found all required details, but validation failed.\n\n"
                f"Validation issue: {validation_message}"
            )

        append_turn(transcript, "assistant", assistant_reply)

        return {
            "status": "collecting",
            "assistant_reply": assistant_reply,
            "submitted": False,
            "extracted_so_far": extracted,
            "validation_message": validation_message
        }

    # Submit
    submit_result = Submit_Intake_Form(extracted)

    budget_note = get_budget_advisory(
        extracted["service_requested"],
        extracted["budget_estimate"]
    )

    assistant_reply = (
        f"Thank you — your intake has been submitted successfully! "
        f"(Reference: {submit_result['submission_id']})\n\n"
        f"Summary\n"
        f"Name: {extracted['client_name']}\n"
        f"Email: {extracted['contact_email']}\n"
        f"Service: {extracted['service_requested']}\n"
        f"Budget: {format_budget(extracted['budget_estimate'])}\n"
    )

    if budget_note:
        assistant_reply += f"\nBudget advisory: {budget_note}"

    append_turn(transcript, "assistant", assistant_reply)

    return {
        "status": "submitted",
        "assistant_reply": assistant_reply,
        "submitted": True,
        "payload": extracted,
        "submission_id": submit_result["submission_id"]
    }


# ---------------------------
# Streamlit UI
# ---------------------------
def streamlit_main():
    st.set_page_config(
        page_title="Neural Axis Intake Coordinator",
        page_icon="🤖",
        layout="centered"
    )

    if "transcript" not in st.session_state:
        st.session_state.transcript = []

    st.title("Neural Axis Intake Coordinator — Aria")
    st.caption("Chat with Aria to submit your project intake.")

    # Welcome message
    if not st.session_state.transcript:
        with st.chat_message("assistant"):
            st.write(
                "Hello! I'm Aria, the Neural Axis Intake Coordinator.\n\n"
                "Please share:\n"
                "- your name\n"
                "- your email\n"
                "- the service you want\n"
                "- your budget"
            )

    # Chat history
    for turn in st.session_state.transcript:
        role = "user" if turn["role"] == "user" else "assistant"
        with st.chat_message(role):
            st.write(turn["message"])

    # Chat input
    user_input = st.chat_input("Type your message here...")

    if user_input:
        process_user_message(st.session_state.transcript, user_input)
        st.rerun()

    st.divider()

    col1, col2 = st.columns([1, 1])

    with col1:
        if st.button("Reset Conversation", use_container_width=True):
            st.session_state.transcript = []
            st.rerun()

    with col2:
        st.button("Ready for Review", use_container_width=True, disabled=True)


# ---------------------------
# Entry point
# ---------------------------
if __name__ == "__main__":
    streamlit_main()
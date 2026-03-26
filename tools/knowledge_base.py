import json
import os
from difflib import get_close_matches

KB_PATH = os.path.join("data", "knowledge_base.json")


def load_kb():
    with open(KB_PATH, "r", encoding="utf-8") as f:
        kb = json.load(f)

    # Safety defaults
    if "services" not in kb:
        kb["services"] = []
    if "faq" not in kb:
        kb["faq"] = []

    return kb


def Query_Knowledge_Base(query: str):
    kb = load_kb()
    services = kb.get("services", [])
    faq = kb.get("faq", [])

    query_lower = query.lower().strip()

    # ---------------------------
    # Direct service matching
    # ---------------------------
    matched_services = []
    for service in services:
        service_name = service.get("name", "").strip()
        if service_name and service_name.lower() in query_lower:
            matched_services.append(service)

    # ---------------------------
    # Fuzzy keyword matching
    # ---------------------------
    if not matched_services:
        for service in services:
            service_name = service.get("name", "").strip().lower()
            if service_name and any(word in query_lower for word in service_name.split()):
                matched_services.append(service)

    # ---------------------------
    # FAQ matching
    # ---------------------------
    matched_faq = []
    for item in faq:
        question = item.get("q", "").strip().lower()
        if question and any(word in query_lower for word in question.split()):
            matched_faq.append(item)

    # ---------------------------
    # Closest service name suggestions
    # ---------------------------
    service_names = [s.get("name", "").strip() for s in services if s.get("name")]
    close = get_close_matches(query, service_names, n=3, cutoff=0.2)

    result = {
        "matched_services": matched_services,
        "matched_faq": matched_faq,
        "available_services": service_names,
        "closest_service_names": close
    }

    return result
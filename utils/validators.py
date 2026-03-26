import re
from tools.knowledge_base import load_kb


def is_valid_email(email: str) -> bool:
    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    return bool(re.match(pattern, email))


def get_service_names():
    kb = load_kb()
    return [s["name"].strip() for s in kb["services"]]


def service_exists(service_name: str) -> bool:
    if not service_name:
        return False

    normalized_input = service_name.strip().lower()
    normalized_services = [s.strip().lower() for s in get_service_names()]

    return normalized_input in normalized_services
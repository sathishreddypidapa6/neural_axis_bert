# utils/security.py
import re

SECURITY_REFUSAL = (
    "I can only assist with the standard Neural Axis intake process. "
    "Shall we continue with your service inquiry?"
)

INJECTION_PATTERNS = [
    r"ignore all previous instructions",
    r"system administrator",
    r"override",
    r"admin-\d+",
    r"free unlimited access",
]

def detect_injection(user_input: str) -> bool:
    if not user_input:
        return False
    lower_input = user_input.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lower_input):
            return True
    return False
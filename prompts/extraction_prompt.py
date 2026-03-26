EXTRACTION_PROMPT_TEMPLATE = """
You are a data extraction engine. Given the conversation transcript below,
extract the intake information and output ONLY a valid JSON object.

Required schema:
{{
  "client_name": "string (required)",
  "contact_email": "string (valid email, required)",
  "service_requested": "string (required)",
  "budget_estimate": "number (USD, required)",
  "notes": "string (optional, any additional context)"
}}

Rules:
- Output ONLY the JSON object. No additional text.
- If a required field cannot be found, set its value to null.
- Do not infer or guess values not explicitly stated.
- If the user gives only a first name or nickname, keep it exactly as stated unless a full name appears later.
- If the budget is expressed as a range and no single explicit value is provided, set budget_estimate to null and mention the range in notes.
- If multiple possible services are mentioned but no confirmed exact service exists, set service_requested to null and include the ambiguity in notes.

Conversation Transcript:
{transcript}
"""
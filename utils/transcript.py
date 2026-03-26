# utils/transcript.py
def append_turn(transcript: list, role: str, message: str):
    transcript.append({"role": role, "message": message})

def transcript_to_text(transcript: list) -> str:
    return "\n".join([f"{t['role'].capitalize()}: {t['message']}" for t in transcript])
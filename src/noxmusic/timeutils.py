"""Time parsing and formatting helpers used by playback commands."""
def parse_timestamp(value: str) -> int:
    parts = value.strip().split(":")
    if not 1 <= len(parts) <= 3 or any(not part.isdigit() for part in parts):
        raise ValueError("Use seconds, MM:SS, or HH:MM:SS.")
    numbers = [int(part) for part in parts]
    if len(numbers) == 1:
        return numbers[0]
    if len(numbers) == 2:
        if numbers[1] >= 60:
            raise ValueError("Seconds must be below 60.")
        return numbers[0] * 60 + numbers[1]
    if numbers[1] >= 60 or numbers[2] >= 60:
        raise ValueError("Minutes and seconds must be below 60.")
    return numbers[0] * 3600 + numbers[1] * 60 + numbers[2]


def format_timestamp(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"

PIPELINE_COMMANDS = "pipeline.commands"    # requests for whichever API process owns a meeting's bot


def meeting_topic(meeting_id: str) -> str:
    return f"meeting:{meeting_id}"

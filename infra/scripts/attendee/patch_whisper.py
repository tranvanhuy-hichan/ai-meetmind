from pathlib import Path
import sys


def patch(source: str) -> str:
    if "# MeetMind local Whisper chunks" in source:
        return source

    size_method = "    def non_streaming_audio_utterance_size_limit(self):\n"
    silence_method = "    def non_streaming_audio_silence_duration_limit(self):\n"
    for anchor in (size_method, silence_method):
        if source.count(anchor) != 1:
            raise RuntimeError("Attendee source changed; review the Whisper chunk patch before starting bots")

    size_check = '''        # MeetMind local Whisper chunks: size is PCM bytes at the adapter's actual sample rate.
        if os.getenv("MEETMIND_LOCAL_WHISPER") == "1" and self.get_recording_transcription_provider() == TranscriptionProviders.OPENAI:
            seconds = max(1.0, min(30.0, float(os.getenv("WHISPER_CHUNK_SECONDS", "5"))))
            return int(seconds * self.get_per_participant_audio_sample_rate() * 2)
'''
    silence_check = '''        if os.getenv("MEETMIND_LOCAL_WHISPER") == "1" and self.get_recording_transcription_provider() == TranscriptionProviders.OPENAI:
            return max(0.2, min(3.0, float(os.getenv("WHISPER_SILENCE_SECONDS", "0.8"))))
'''
    source = source.replace(size_method, size_method + size_check)
    return source.replace(silence_method, silence_method + silence_check)


def patch_provider(source: str) -> str:
    before = '        transcription = {"transcript": result.get("text", "")}'
    after = '        transcription = {"transcript": result.get("text", ""), "language": result.get("language", "")}'
    if after in source:
        return source
    if source.count(before) != 1:
        raise RuntimeError("Attendee provider changed; review the Whisper language patch")
    return source.replace(before, after)


def patch_streaming(source: str) -> str:
    source = _skip_batch_capture_when_streaming(source)
    return _attach_speaker_name(source)


def patch_local_socket(source: str) -> str:
    before = '                    if not audio_url.lower().startswith("wss://"):'
    marker = '                    # MeetMind: permit plaintext only on the local Docker/loopback transport'
    patched_check = '                    if not audio_url.lower().startswith("wss://") and not local_socket:'
    after = marker + """ or a private network.
                    # A transcription worker is a private IPv4 address; anything on the internet still needs wss://.
                    import ipaddress
                    from urllib.parse import urlparse
                    audio_host = urlparse(audio_url).hostname or ""
                    try:
                        private_host = not ipaddress.IPv4Address(audio_host).is_global
                    except ValueError:
                        private_host = audio_host in {"host.docker.internal", "localhost", "transcription"}
                    local_socket = (os.getenv("MEETMIND_LOCAL_WHISPER") == "1" and
                                    audio_url.startswith("ws://") and private_host)
""" + patched_check

    if marker in source:    # patched before, possibly by an older version of this script
        start = source.index(marker)
        end = source.index(patched_check, start) + len(patched_check)
        return source[:start] + after + source[end:]
    if source.count(before) != 1:
        raise RuntimeError('Attendee websocket validation changed')
    return source.replace(before, after)


def patch_socket_client(source: str) -> str:
    before = '        if self.connection_state == self.CONNECTED:\n            self.send_queue.put(message)'
    after = ('        # MeetMind: retain the first audio frames while the socket connects.\n'
             '        if self.connection_state in [self.CONNECTED, self.CONNECTING] and self.send_queue.qsize() < 1000:\n'
             '            self.send_queue.put(message)')
    if '# MeetMind: retain the first audio frames' in source:
        return source
    if source.count(before) != 1:
        raise RuntimeError('Attendee websocket send queue changed')
    return source.replace(before, after)


def _skip_batch_capture_when_streaming(source: str) -> str:
    if '# MeetMind: raw streaming owns recognition' in source:
        return source

    before = '        if self.should_capture_audio_chunks():\n            sinks.append('
    after = ('        # MeetMind: raw streaming owns recognition; avoid running the batch provider twice.\n'
             '        if self.should_capture_audio_chunks() and not (os.getenv("MEETMIND_WHISPER_STREAMING") == "1" and self.pipeline_configuration.websocket_stream_per_participant_audio):\n            sinks.append(')
    if source.count(before) != 1:
        raise RuntimeError('Attendee audio routing changed')
    return source.replace(before, after)


def _attach_speaker_name(source: str) -> str:
    if '# MeetMind: attach the platform speaker name' in source:
        return source

    anchor = '        self.websocket_client_manager.send_per_participant_audio(payload)'
    if source.count(anchor) != 1:
        raise RuntimeError('Attendee audio payload changed')
    speaker_name = '''        # MeetMind: attach the platform speaker name to raw audio.
        participant = self.get_participant(speaker_id) or {}
        payload["data"]["participant_name"] = participant.get("participant_full_name") or participant.get("full_name") or participant.get("name") or "Người nói"
'''
    return source.replace(anchor, speaker_name + anchor)


def _patch_bot_controller(source: str) -> str:
    source = patch(source)
    return patch_streaming(source)


def main() -> None:
    root = Path("infra/attendee/upstream")
    if len(sys.argv) > 1:
        root = Path(sys.argv[1])

    files = [
        (root / "bots/bot_controller/bot_controller.py", _patch_bot_controller),
        (root / "bots/tasks/process_utterance_task.py", patch_provider),
        (root / "bots/serializers.py", patch_local_socket),
        (root / "bots/bot_controller/bot_websocket_client.py", patch_socket_client),
    ]

    # Patch every file in memory first, so that a changed vendor file leaves all of them untouched.
    updates = []
    for path, transform in files:
        result = transform(path.read_text())
        updates.append((path, result))

    for path, result in updates:
        if result != path.read_text():
            path.write_text(result)
    print("Attendee: local Whisper chunk limits and detected language ready")


if __name__ == "__main__":
    main()

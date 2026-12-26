"""Optional online Tamil speech output. Call only after the user opts in."""
import asyncio

async def tamil_audio(text):
    import edge_tts
    audio=bytearray()
    async for chunk in edge_tts.Communicate(text, "ta-IN-PallaviNeural").stream():
        if chunk["type"]=="audio":
            audio.extend(chunk["data"])
            if len(audio)>4*1024*1024:
                raise ValueError("Audio response too large.")
    if not audio:
        raise ValueError("Speech service returned no audio.")
    return bytes(audio)

def render_tamil(text):
    return asyncio.run(asyncio.wait_for(tamil_audio(text),timeout=30))

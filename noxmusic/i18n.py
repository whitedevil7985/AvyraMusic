"""English/Hindi response localization for NoxMusic."""
from __future__ import annotations

from .storage import get_setting

EXACT = {
    "Your group voice-chat music companion.": "Aapka group voice-chat music companion.",
    "Add me and an assistant account to your group, start a voice chat, then use <code>/play song name</code>.": "Mujhe aur assistant account ko group mein add karein, voice chat start karein, phir <code>/play song name</code> use karein.",
    "🎧 NoxMusic Commands": "🎧 NoxMusic Commands",
    "The queue is empty.": "Queue khaali hai.",
    "Only group admins can skip tracks.": "Sirf group admins track skip kar sakte hain.",
    "Only group admins can pause playback.": "Sirf group admins playback pause kar sakte hain.",
    "Only group admins can resume playback.": "Sirf group admins playback resume kar sakte hain.",
    "Only group admins can stop playback.": "Sirf group admins playback stop kar sakte hain.",
    "Only group admins can edit the queue.": "Sirf group admins queue edit kar sakte hain.",
    "Only group admins can clear the queue.": "Sirf group admins queue clear kar sakte hain.",
    "Only group admins can change loop mode.": "Sirf group admins loop mode badal sakte hain.",
    "Only group admins can change volume.": "Sirf group admins volume badal sakte hain.",
    "Only group admins can mute playback.": "Sirf group admins playback mute kar sakte hain.",
    "Only group admins can unmute playback.": "Sirf group admins playback unmute kar sakte hain.",
    "Only group admins and authorized users can force-play.": "Force-play sirf group admins aur authorized users kar sakte hain.",
    "Only group admins and authorized users can play music.": "Music sirf group admins aur authorized users chala sakte hain.",
    "Only group admins or authorized users can change play mode.": "Play mode sirf group admins ya authorized users badal sakte hain.",
    "Only group admins can change the language.": "Language sirf group admins badal sakte hain.",
    "This command is owner-only.": "Yeh command sirf bot owner ke liye hai.",
    "Reply to a user or provide a numeric user ID.": "Kisi user ke message par reply karein ya numeric user ID dein.",
    "Anonymous admins cannot request tracks. Send the command from your personal account.": "Anonymous admin track request nahi kar sakte. Apne personal account se command bhejein.",
    "🛠 NoxMusic is under maintenance. Please try again later.": "🛠 NoxMusic maintenance mein hai. Thodi der baad try karein.",
    "Assistant session missing. Configure <code>STRING_SESSIONS</code> first.": "Assistant session nahi mili. Pehle <code>STRING_SESSIONS</code> configure karein.",
    "Reply to an audio file or use <code>/play song name</code>.": "Audio file par reply karein ya <code>/play song name</code> use karein.",
    "Usage: /loop on|off": "Istemaal: /loop on|off",
    "Usage: /maintenance on|off|status": "Istemaal: /maintenance on|off|status",
    "Usage: /adminmode on|off|status": "Istemaal: /adminmode on|off|status",
    "Usage: /playmode everyone|admin": "Istemaal: /playmode everyone|admin",
    "Usage: /lang en|hi": "Istemaal: /lang en|hi",
    "Usage: /broadcast your message (or reply to any message/media).": "Istemaal: /broadcast apna message (ya kisi message/media par reply karke).",
    "The replied document is not an audio file.": "Reply kiya gaya document audio file nahi hai.",
    "Reply to an audio, voice, or audio document.": "Audio, voice ya audio document par reply karein.",
    "Telegram bot audio downloads are limited to 20 MiB.": "Telegram bot audio download ki limit 20 MiB hai.",
    "No playable result was found.": "Koi playable result nahi mila.",
    "No playable video result was found.": "Koi playable video result nahi mila.",
}
REPLACEMENTS = (
    ("Your group voice-chat music companion.", "Aapka group voice-chat music companion."),
    ("Add me and an assistant account to your group, start a voice chat, then use", "Mujhe aur assistant account ko group mein add karein, voice chat start karein, phir"),
    ("play or queue audio", "audio chalaayein ya queue karein"),
    ("force play and clear queue", "force play aur queue clear karein"),
    ("play video", "video chalaayein"),
    ("force video playback", "force video playback"),
    ("Reply to an audio/voice file with /play to stream it.", "Audio/voice file par /play reply karke stream karein."),
    ("🔎 Finding your track…", "🔎 Aapka track dhoondh rahe hain…"),
    ("Now:", "Abhi:"),
    ("▶️ Now Playing", "▶️ Abhi chal raha hai"),
    ("➕ Added to queue", "➕ Queue mein add hua"),
    ("Requested by", "Request kiya"),
    ("Couldn't start voice chat:", "Voice chat start nahi ho paaya:"),
    ("Couldn't find that track:", "Track nahi mila:"),
    ("⏭️ Skipped. Now playing:", "⏭️ Skip kiya. Ab chal raha hai:"),
    ("⏹️ Queue finished. Left the voice chat.", "⏹️ Queue khatam. Voice chat chhod diya."),
    ("⏸️ Playback paused.", "⏸️ Playback pause kar diya."),
    ("▶️ Playback resumed.", "▶️ Playback resume kar diya."),
    ("⏹️ Playback stopped and queue cleared.", "⏹️ Playback band aur queue clear kar di."),
    ("🧹 Cleared", "🧹 Clear kiye"),
    ("pending track(s). Current playback continues.", "pending track. Current playback chalta rahega."),
    ("🔊 Volume set to", "🔊 Volume set hua"),
    ("🔇 Playback muted.", "🔇 Playback mute kar diya."),
    ("🔊 Playback unmuted.", "🔊 Playback unmute kar diya."),
    ("Skip failed:", "Skip fail hua:"),
    ("Pause failed:", "Pause fail hua:"),
    ("Resume failed:", "Resume fail hua:"),
    ("Stop failed:", "Stop fail hua:"),
    ("Remove failed:", "Remove fail hua:"),
    ("Move failed:", "Move fail hua:"),
    ("Volume failed:", "Volume fail hua:"),
    ("Mute failed:", "Mute fail hua:"),
    ("Unmute failed:", "Unmute fail hua:"),
    ("🗑 Removed:", "🗑 Remove hua:"),
    ("↕️ Moved queue item", "↕️ Queue item move hua"),
    ("🎚 Play mode set to", "🎚 Play mode set hua"),
    ("🌐 Group language:", "🌐 Group language:"),
    ("📢 Broadcast finished.", "📢 Broadcast complete."),
    ("✅ Sent:", "✅ Bheje:"),
    ("❌ Failed:", "❌ Fail:"),
    ("Couldn't", "Nahi ho paaya"),
)

def translate(chat_id: int, text: str) -> str:
    """Translate bot-authored text when a group has selected Hindi."""
    if get_setting(f"language:{chat_id}", "en") != "hi":
        return text
    result = EXACT.get(text, text)
    for source, target in REPLACEMENTS:
        result = result.replace(source, target)
    return result

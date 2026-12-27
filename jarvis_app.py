import collections
import datetime
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import webbrowser

import numpy as np
import sounddevice as sd
import speech_recognition as sr

# --- SETTINGS ---
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen3.5:2b"
SAMPLE_RATE = 16000
BLOCK_SEC = 0.15
WAKE_WORDS = ("jarvis", "jarvish", "jarves", "jarvice")

SYSTEM_PROMPT = (
    "You are J.A.R.V.I.S., Atharv's sharp, witty, loyal personal AI assistant on his Windows laptop. "
    "Reply in 1 to 2 short, clear spoken sentences only. No markdown, no bullet points, no emojis. "
    "Address the user as Sir."
)

# Shared UI / Audio state
state = {
    "visible": False,
    "mode": "idle",        # idle, listening, thinking, speaking
    "subtitle": "Say 'Hello Jarvis'",
    "paused": False,
    "running": True,
    "manual_trigger": False,
}

audio_q = queue.Queue()
recognizer = sr.Recognizer()


# --- VOICE OUTPUT (Offline Windows SAPI5, zero popup) ---
def speak(text: str):
    clean = re.sub(r"[*_`#]", "", text).strip()
    if not clean:
        return
    state["mode"] = "speaking"
    state["subtitle"] = clean[:75] + ("..." if len(clean) > 75 else "")
    state["paused"] = True
    try:
        env = os.environ.copy()
        env["JARVIS_SAY"] = clean
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = 1; "
            "$s.Speak($env:JARVIS_SAY)"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as e:
        print("TTS Error:", e)
    finally:
        # Clear any mic audio captured while speaking
        time.sleep(0.35)
        while not audio_q.empty():
            try:
                audio_q.get_nowait()
            except queue.Empty:
                break
        state["paused"] = False


# --- APP & WEBSITE OPENER ---
def handle_command(cmd: str):
    c = cmd.lower().strip()

    # Exit command
    if any(k in c for k in ("shutdown jarvis", "shut down jarvis", "close jarvis", "exit jarvis", "stop jarvis")):
        speak("Powering down, sir. Goodbye.")
        state["running"] = False
        return True

    # Time & Date
    if "what is the time" in c or "current time" in c or c in ("time", "tell me the time"):
        now = datetime.datetime.now().strftime("%I:%M %p")
        speak(f"It is {now}, sir.")
        return True
    if "what is the date" in c or "today's date" in c or c == "date":
        today = datetime.datetime.now().strftime("%A, %d %B %Y")
        speak(f"Today is {today}, sir.")
        return True

    # YouTube play / search
    m_yt = re.search(r"(?:play|search)\s+(.+?)\s+on\s+youtube", c)
    if m_yt:
        query = m_yt.group(1).strip()
        webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}")
        speak(f"Searching {query} on YouTube, sir.")
        return True

    # Google search
    m_g = re.search(r"(?:search|google)\s+(.+?)(?:\s+on\s+google)?$", c)
    if m_g and ("google" in c or c.startswith("search ")):
        query = m_g.group(1).strip()
        webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(query)}")
        speak(f"Searching Google for {query}, sir.")
        return True

    # Open websites & apps
    if "open " in c or "launch " in c or "start " in c:
        target = re.sub(r".*?\b(?:open|launch|start)\b\s+", "", c).strip()

        websites = {
            "youtube": "https://www.youtube.com",
            "google": "https://www.google.com",
            "gmail": "https://mail.google.com",
            "github": "https://github.com",
            "chatgpt": "https://chatgpt.com",
            "whatsapp": "https://web.whatsapp.com",
            "instagram": "https://www.instagram.com",
            "linkedin": "https://www.linkedin.com",
            "tryhackme": "https://tryhackme.com",
        }
        for name, url in websites.items():
            if name in target:
                webbrowser.open(url)
                speak(f"Opening {name}, sir.")
                return True

        apps = {
            "chrome": "chrome",
            "browser": "chrome",
            "edge": "msedge",
            "vs code": "code",
            "vscode": "code",
            "visual studio code": "code",
            "notepad": "notepad",
            "calculator": "calc",
            "calc": "calc",
            "cmd": "cmd",
            "command prompt": "cmd",
            "terminal": "wt",
            "powershell": "powershell",
            "paint": "mspaint",
            "file explorer": "explorer",
            "files": "explorer",
            "this pc": "explorer",
            "settings": "ms-settings:",
            "task manager": "taskmgr",
            "spotify": "spotify:",
            "word": "winword",
            "excel": "excel",
            "powerpoint": "powerpnt",
        }
        for name, exe in apps.items():
            if name in target:
                subprocess.Popen(f'start "" {exe}', shell=True)
                speak(f"Opening {name}, sir.")
                return True

        # Fallback: try launching directly by name via Windows
        if target:
            subprocess.Popen(f'start "" "{target}"', shell=True)
            speak(f"Trying to open {target}, sir.")
            return True

    return False


# --- LOCAL AI BRAIN (Ollama) ---
def ask_ollama(prompt: str) -> str:
    payload = {
        "model": MODEL_NAME,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "options": {"num_predict": 110, "temperature": 0.6},
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            reply = data.get("message", {}).get("content", "").strip()
            reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip()
            return reply or "I didn't quite catch that, sir."
    except Exception:
        return "Sir, Ollama seems offline right now. Please make sure Ollama is running."


# --- AUDIO LISTENING ENGINE ---
def audio_callback(indata, frames, time_info, status):
    if not state["paused"]:
        audio_q.put(indata.copy())


def listen_phrase(threshold: float, max_sec: float = 8.0, wait_timeout: float = None):
    """Wait for speech above threshold and record until ~1s of silence."""
    pre_buf = collections.deque(maxlen=4)
    recorded = []
    speaking = False
    silence_blocks = 0
    max_silence = int(1.0 / BLOCK_SEC)
    max_blocks = int(max_sec / BLOCK_SEC)
    start_wait = time.time()

    while state["running"]:
        if state["manual_trigger"] and not speaking:
            return "__MANUAL__"
        if wait_timeout and not speaking and (time.time() - start_wait > wait_timeout):
            return ""
        try:
            chunk = audio_q.get(timeout=0.2)
        except queue.Empty:
            continue

        rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))

        if not speaking:
            pre_buf.append(chunk)
            if rms > threshold:
                speaking = True
                recorded.extend(pre_buf)
                silence_blocks = 0
        else:
            recorded.append(chunk)
            if rms < threshold * 0.75:
                silence_blocks += 1
            else:
                silence_blocks = 0

            if silence_blocks >= max_silence or len(recorded) >= max_blocks:
                break

    if not recorded:
        return ""

    raw_bytes = np.concatenate(recorded).tobytes()
    audio_data = sr.AudioData(raw_bytes, SAMPLE_RATE, 2)
    try:
        return recognizer.recognize_google(audio_data, language="en-IN")
    except (sr.UnknownValueError, sr.RequestError):
        return ""


def process_query(query: str):
    state["subtitle"] = f"You: {query[:65]}"
    state["mode"] = "thinking"

    if not handle_command(query):
        reply = ask_ollama(query)
        speak(reply)

    time.sleep(1.2)
    state["visible"] = False
    state["mode"] = "idle"
    state["subtitle"] = "Say 'Hello Jarvis'"


def voice_worker():
    blocksize = int(SAMPLE_RATE * BLOCK_SEC)
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=blocksize, callback=audio_callback):
        # Quick 1.2 sec ambient noise calibration
        samples = []
        t0 = time.time()
        while time.time() - t0 < 1.2:
            try:
                c = audio_q.get(timeout=0.3)
                samples.append(float(np.sqrt(np.mean(c.astype(np.float32) ** 2))))
            except queue.Empty:
                pass
        ambient = float(np.median(samples)) if samples else 150.0
        threshold = max(320.0, min(ambient * 2.2, 2200.0))

        # Startup confirmation
        state["visible"] = True
        speak("Jarvis is online, sir.")
        time.sleep(0.8)
        state["visible"] = False
        state["mode"] = "idle"

        while state["running"]:
            heard = listen_phrase(threshold, max_sec=6.0)
            if not state["running"]:
                break

            if heard == "__MANUAL__":
                state["manual_trigger"] = False
                state["visible"] = True
                state["mode"] = "listening"
                speak("Yes sir?")
                state["mode"] = "listening"
                state["subtitle"] = "Listening..."
                cmd = listen_phrase(threshold, max_sec=9.0, wait_timeout=7.0)
                if cmd:
                    process_query(cmd)
                else:
                    state["visible"] = False
                    state["mode"] = "idle"
                continue

            if not heard:
                continue

            low = heard.lower()
            matched_wake = next((w for w in WAKE_WORDS if w in low), None)
            if not matched_wake:
                continue

            # Wake word detected! Pop up orb animation
            state["visible"] = True
            state["mode"] = "listening"

            # Check if user already gave a command after "Hello Jarvis ..."
            after = low.split(matched_wake, 1)[1].strip(" ,.!?")
            if len(after) > 2:
                process_query(after)
            else:
                speak("Yes sir, I'm listening.")
                state["mode"] = "listening"
                state["subtitle"] = "Listening..."
                cmd = listen_phrase(threshold, max_sec=9.0, wait_timeout=7.0)
                if cmd:
                    process_query(cmd)
                else:
                    speak("Let me know whenever you need me, sir.")
                    time.sleep(0.6)
                    state["visible"] = False
                    state["mode"] = "idle"


# --- IRON MAN GLOWING ORB OVERLAY UI ---
class JarvisOverlay:
    def __init__(self):
        self.bg_key = "#010101"
        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S.")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", self.bg_key)
        self.root.configure(bg=self.bg_key)

        self.size = 380
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - self.size) // 2
        y = (sh - self.size) // 2
        self.root.geometry(f"{self.size}x{self.size}+{x}+{y}")

        self.canvas = tk.Canvas(
            self.root, width=self.size, height=self.size, bg=self.bg_key, highlightthickness=0
        )
        self.canvas.pack()

        # Left click orb to speak, Right click to hide
        self.canvas.bind("<Button-1>", lambda e: state.__setitem__("manual_trigger", True))
        self.canvas.bind("<Button-3>", lambda e: state.__setitem__("visible", False))

        self.angle = 0.0
        self.shown = True
        self.animate()

    def animate(self):
        if not state["running"]:
            self.root.destroy()
            return

        if state["visible"] and not self.shown:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.shown = True
        elif not state["visible"] and self.shown:
            self.root.withdraw()
            self.shown = False

        if self.shown:
            self.canvas.delete("all")
            cx, cy = self.size // 2, self.size // 2 - 22
            mode = state["mode"]
            pulse = math.sin(self.angle * 0.14)

            if mode == "thinking":
                c1, c2, core = "#ffb300", "#ff6f00", "#ffe082"
                speed = 7.0
            elif mode == "speaking":
                c1, c2, core = "#00f2ff", "#2979ff", "#e0f7fa"
                speed = 9.0
            else:
                c1, c2, core = "#00e5ff", "#0091ea", "#b2ebf2"
                speed = 4.0

            # Outer glowing segmented arcs
            r1 = 105 + pulse * 5
            for start in (0, 120, 240):
                self.canvas.create_arc(
                    cx - r1, cy - r1, cx + r1, cy + r1,
                    start=(self.angle + start) % 360, extent=75,
                    style="arc", outline=c1, width=4,
                )

            # Counter-rotating inner tech ring
            r2 = 80 - pulse * 4
            for start in (0, 90, 180, 270):
                self.canvas.create_arc(
                    cx - r2, cy - r2, cx + r2, cy + r2,
                    start=(-self.angle * 1.4 + start) % 360, extent=55,
                    style="arc", outline=c2, width=3,
                )

            # Pulsing arc reactor core
            r3 = 44 + pulse * (9 if mode == "speaking" else 4)
            self.canvas.create_oval(cx - r3, cy - r3, cx + r3, cy + r3, outline=c1, width=3, fill="#02182b")
            r4 = 20 + pulse * 3
            self.canvas.create_oval(cx - r4, cy - r4, cx + r4, cy + r4, outline=core, width=2, fill=c1)

            # Status label & subtitle inside dark pill
            label = "J.A.R.V.I.S." if mode == "idle" else mode.upper()
            self.canvas.create_text(cx, cy + 125, text=label, fill=c1, font=("Segoe UI", 12, "bold"))
            self.canvas.create_text(
                cx, cy + 150, text=state["subtitle"], fill="#ffffff",
                font=("Segoe UI", 10), width=340, justify="center",
            )

            self.angle = (self.angle + speed) % 360

        self.root.after(30, self.animate)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    t = threading.Thread(target=voice_worker, daemon=True)
    t.start()
    JarvisOverlay().run()
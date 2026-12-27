# J.A.R.V.I.S. — Local Voice-Activated AI Desktop Assistant

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Local AI](https://img.shields.io/badge/Local%20LLM-Ollama-black)
![Interface](https://img.shields.io/badge/UI-Floating%20Desktop%20Overlay-00bcd4)
![Privacy](https://img.shields.io/badge/Privacy-100%25%20Offline%20%26%20Self--Hosted-22c55e)

**J.A.R.V.I.S.** is a real-time, voice-activated desktop AI assistant powered by a **local Ollama LLM**. Built for privacy and low-latency desktop automation, it listens continuously in the background, executes OS-level voice commands, answers complex queries offline, and displays live status feedback through a floating HUD overlay — with **zero paid cloud API keys**.

---

## System Workflow

```mermaid
flowchart LR
    A[Microphone Stream] -->|audio_callback & listen_phrase| B[Background Voice Worker]
    B --> C[Query Router<br/>process_query]
    C -->|System Action| D[Command Handler<br/>handle_command]
    C -->|AI Reasoning| E[Local LLM<br/>ask_ollama]
    D --> F[Voice Response<br/>speak]
    E --> F
    B -.->|Live State Updates| G[JarvisOverlay Desktop HUD]
```

---

## Key Features

* **Real-Time Voice Capture:** Continuous audio stream monitoring (`audio_callback`) with dynamic silence/volume threshold detection (`listen_phrase`) so you can speak naturally without push-to-talk friction.
* **100% Local AI Brain (Ollama):** Routes conversational and technical queries to a locally hosted Ollama model (`ask_ollama`) — complete data privacy and zero recurring API costs.
* **Desktop Command Automation:** Dedicated command router (`handle_command`) to launch apps, automate daily workflows, and control system tasks via voice.
* **Non-Blocking Multi-Threaded Engine:** Dedicated background `voice_worker()` keeps the UI smooth and responsive while processing speech and LLM inference.
* **Interactive Floating Overlay (`JarvisOverlay`):** Clean desktop HUD providing live visual feedback while listening, thinking, and speaking.

---

## Quick Start

1. **Clone the repository**
   ```bash
   git clone [https://github.com/atharvbodhe92-lgtm/jarvis-ai.git](https://github.com/atharvbodhe92-lgtm/jarvis-ai.git)
   cd jarvis-ai
   ```

2. **Start Ollama locally**
   Ensure [Ollama](https://ollama.com) is installed and running on your machine with your configured model pulled.

3. **Install Python dependencies & launch**
   ```bash
   python jarvis_app.py
   ```

---

*Built by **Student Web Solutions**.*

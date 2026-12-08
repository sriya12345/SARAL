# SARAL: Simplified And Automated Research Amplification and Learning

SARAL AI is a full-stack application that automates the process of converting research papers (LaTeX or arXiv) into engaging educational videos. The system leverages AI for script generation, slide creation, audio narration, and video synthesis, providing a seamless workflow from paper upload to downloadable media.

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Paper ↔ Code Mapping](#paper--code-mapping)
- [Tutorial](#tutorial)
- [System Requirements](#system-requirements)
- [Project Structure](#project-structure)
- [Installation](#installation)
  - [macOS Setup](#macos-setup)
  - [Ubuntu Setup](#ubuntu-setup)
  - [Windows Setup](#windows-setup)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Workflow Guide](#workflow-guide)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [API Overview](#api-overview)
- [Customization](#customization)
- [License](#license)
- [Acknowledgements](#acknowledgements)

---

## Overview

SARAL AI transforms research papers into professional educational videos through a structured workflow:

1. **API Keys Setup:** Configure required API keys for AI and TTS services.
2. **Paper Upload:** Submit papers via arXiv links or direct LaTeX uploads.
3. **Script Generation:** Convert paper content into narration scripts using AI.
4. **Slides Generation:** Create presentation slides with bullet points and images.
5. **Video Production:** Generate the final video with narration and visuals.

---

## Features

- **Multiple Input Methods:** Upload LaTeX ZIPs or import from arXiv.
- **AI-Generated Scripts:** Uses Google Gemini API for educational narration.
- **Interactive Editor:** Edit title, section scripts, and bullet points.
- **Image Selection:** Assign extracted figures to slides.
- **Multilingual Support:** Generate videos in English or Hindi (with Hinglish technical terms).
- **Professional Output:** Download videos, LaTeX sources, and PDF slides.
- **Modern UI:** Responsive React frontend with dark mode.
- **Paper ↔ Code Mapping:** Link each step of a paper's method to the functions that implement it in the paper's GitHub repository (see below).

---

## Paper ↔ Code Mapping

> Added in this fork by [Sriya Desabhatla](https://github.com/sriya12345). Started at Megathon 2025, IIIT Hyderabad.

Reading a paper next to its code is hard: the paper says "we compute the simplified loss", the repo has 600 functions across 20 files. This feature reads the paper, lists the steps of its method in order, and links each step to the code that implements it, as an interactive flowchart.

**Example.** On the DDPM paper ([arXiv 2006.11239](https://arxiv.org/abs/2006.11239)) with [denoising-diffusion-pytorch](https://github.com/lucidrains/denoising-diffusion-pytorch) (19 files, 679 functions and classes), it maps every step of the method in 20–40 seconds, for example:

| Paper step | Code |
|---|---|
| Forward diffusion process | `GaussianDiffusion.q_sample` |
| Simplified training objective | `GaussianDiffusion.p_losses` |
| Sampling (Algorithm 2) | `GaussianDiffusion.p_sample_loop` |
| Evaluation | `FIDEvaluation.fid_score` |

**How it works** (`backend/app/mapping/`)

1. **Paper:** text is extracted from the PDF (PyMuPDF) and Gemini lists the method's steps in pipeline order, each with a short description, its section, and keywords.
2. **Code:** the repo is shallow-cloned and indexed. Python files and notebooks are parsed with `ast` (exact names, signatures, docstrings, line ranges); C/C++, Java, MATLAB and JS/TS use lightweight regexes.
3. **Shortlist:** for large repos, symbols are ranked against each step by shared tokens (camelCase/snake_case split, light stemming), so only the ~160 most relevant reach the model.
4. **Mapping:** one Gemini call matches steps to symbols with a confidence (high / medium / low) and a one-line reason. Ids the model invents are dropped, and steps with no real match stay empty rather than guessed.
5. **Flowchart:** paper steps on the left, code on the right (D3). Click a step for its description and matches, or a code block to see its source. Export as Mermaid or JSON.

Hindi output is supported (Hindi text with English technical terms, as in the rest of SARAL).

**Setup (once)**

Needs Python 3.11+, Git, and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
pip install -U google-generativeai "moviepy==1.0.3"   # tested with google-generativeai 0.8.5
```

Create `backend/.env`:

```
GEMINI_API_KEY=your_key_here
# SARAL_GEMINI_MODEL=gemini-flash-latest   # optional: slower, finer-grained steps
```

**Run (every time)**

```bash
cd backend
venv\Scripts\activate            # or: source venv/bin/activate
uvicorn app.main:app --reload
```

Open http://localhost:8000/mapping-ui/, upload a paper PDF, paste its GitHub repo URL, and click **Map paper to code** (20–40 s). Try it with the DDPM paper (https://arxiv.org/pdf/2006.11239) and `https://github.com/lucidrains/denoising-diffusion-pytorch`. Stop the server with `Ctrl+C`.

**Tests** (offline: no API key or internet needed)

```bash
cd backend
python -m unittest tests.test_mapping -v
```

**API:** `POST /api/mapping/map` (form fields `paper` = PDF, `repo_url`, `lang` = `en` | `hi`) and `GET /api/mapping/snippet`. Interactive docs at http://localhost:8000/docs.

**Troubleshooting**

| Message | Fix |
|---|---|
| `No module named 'moviepy.editor'` | `pip install "moviepy==1.0.3"` (SARAL's video code needs moviepy 1.x) |
| `No Gemini API key` | Add `GEMINI_API_KEY` to `backend/.env` |
| `Gemini quota exceeded` | Free-tier daily limit reached; each run uses 2 requests. Try later or use another key |
| `Could not clone` | Check the repo URL; only public GitHub repos are supported |
| `Could not identify any method steps` | The PDF may be a scanned image with no selectable text |

---

## Tutorial

For a comprehensive step-by-step guide on using SARAL AI, please refer to our detailed tutorial document:

📖 **[Download Tutorial PDF](tutorial.pdf)**

The tutorial covers:
- Complete setup and installation process
- Detailed workflow walkthrough with screenshots
- Best practices for optimal results
- Advanced configuration options

---

## System Requirements

### Backend

- Python 3.9+
- pdflatex/texlive
- poppler-utils
- FFmpeg
- 4GB+ RAM
- 2GB+ disk space

### Frontend

- Node.js 16+
- npm 8+ or yarn 1.22+
- Modern web browser

---

## Project Structure

```
.
├── .gitignore
├── LICENSE
├── README.md
├── backend/
│   ├── .env
│   ├── .python-version
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── models/
│   │   ├── routes/
│   │   ├── services/
│   │   └── utils/
│   └── temp/
│       ├── arxiv_sources/
│       ├── audio/
│       ├── images/
│       ├── latex/
│       ├── latex_template/
│       ├── papers/
│       ├── scripts/
│       ├── slides/
│       ├── title_slides/
│       └── videos/
└── frontend/
    ├── package.json
    ├── README.md
    ├── tailwind.config.js
    ├── public/
    │   ├── favicon.ico
    │   ├── index.html
    │   ├── logo192.png
    │   ├── logo512.png
    │   ├── manifest.json
    │   └── robots.txt
    └── src/
        ├── App.css
        ├── App.js
        ├── App.test.js
        ├── index.css
        ├── index.js
        └── ...
```

---

## Installation

### macOS Setup

#### Backend

```sh
# Install Homebrew if not installed
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Install dependencies
brew install python@3.9 poppler ffmpeg texlive

# Clone the repository
git clone https://github.com/DemocratiseResearch/saral.git
cd saral/backend

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt
```

#### Frontend

```sh
cd ../frontend
npm install
# or
yarn install
```

---

### Ubuntu Setup

#### Backend

```sh
sudo apt update
sudo apt install -y python3.9 python3.9-venv python3-pip poppler-utils ffmpeg texlive-full

git clone https://github.com/DemocratiseResearch/saral.git
cd saral/backend

python3.9 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

#### Frontend

```sh
cd ../frontend
npm install
# or
yarn install
```

---

### Windows Setup

#### Backend

1. Install Python 3.9+ from [python.org](https://www.python.org/downloads/windows/) (add to PATH).
2. Install [MiKTeX](https://miktex.org/download), [Poppler for Windows](https://github.com/oschwartz10612/poppler-windows/releases/), and [FFmpeg](https://www.gyan.dev/ffmpeg/builds/) (add to PATH).
3. Clone the repository and set up the environment:

```sh
git clone https://github.com/DemocratiseResearch/saral.git
cd saral\backend

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
```

#### Frontend

```sh
cd ..\frontend
npm install
# or
yarn install
```

---

## Configuration

### API Keys

Create a `.env` file in the `backend/` directory:

```
GOOGLE_API_KEY=your_gemini_api_key
SARVAM_API_KEY=your_sarvam_api_key
```

- **Google Gemini API Key:** [Google AI Studio](https://makersuite.google.com/)
- **Sarvam TTS API Key (optional):** [Sarvam AI](https://sarvam.ai/)

You can also provide these keys via the web interface at runtime.

---

## Running the Application

### Backend

```sh
cd backend
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API available at [http://localhost:8000](http://localhost:8000).

### Frontend

```sh
cd frontend
npm start
# or
yarn start
```

App available at [http://localhost:3000](http://localhost:3000).

---

## Workflow Guide

1. **API Keys Setup:** Enter your Google Gemini API key (required) and Sarvam TTS API key (optional).
2. **Paper Upload:** Enter an arXiv URL or upload a LaTeX ZIP.
3. **Script Generation:** Generate and edit narration scripts for each section.
4. **Slides Generation:** Assign images to slides and review bullet points.
5. **Video Generation:** Generate audio narration, synthesize the video, and download results.

---

## Troubleshooting

### Backend

- **PDF Conversion Errors:** Ensure `poppler-utils` and LaTeX (`pdflatex`) are installed and in PATH.
- **FFmpeg Errors:** Ensure FFmpeg is installed and in PATH.
- **API Key Errors:** Double-check `.env` formatting and key validity.

### Frontend

- **Connection Errors:** Ensure backend is running and accessible at the configured API URL.
- **Image Loading Issues:** Clear browser cache and check for CORS errors.

For further help, open an issue on [GitHub](https://github.com/DemocratiseResearch/saral/issues).

---

## Development

- **Frontend:** React, Tailwind CSS, React Icons.
- **Backend:** FastAPI, modular services for script generation, media processing, and file management.
- **Styling:** Tailwind CSS with dark mode.
- **Testing:** Use `npm test` (frontend) and your preferred Python test framework (backend).

---

## API Overview

API endpoints are defined in [backend/app/routes/](backend/app/routes/):

- `/papers`: Paper upload and management
- `/scripts`: Script generation and editing
- `/slides`: Slide creation and download
- `/media`: Audio and video generation
- `/images`: Image management

See [http://localhost:8000/docs](http://localhost:8000/docs) for interactive API documentation.

---

## Customization

- **AI Providers:** Configure API keys in `backend/.env`.
- **TTS Voices:** Edit `frontend/src/utils/constants.js` to add or modify TTS voice options.
- **Styling:** Customize Tailwind in `frontend/tailwind.config.js` and CSS in `frontend/src/index.css`.

---

## Acknowledgements

- [Create React App](https://github.com/facebook/create-react-app)
- [FastAPI](https://fastapi.tiangolo.com/)
- [Tailwind CSS](https://tailwindcss.com/)
- [OpenAI](https://openai.com/)
- [Google Cloud](https://cloud.google.com/)

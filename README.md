# AI Career Assistant

A Telegram chatbot that uses an LLM (OpenAI API) to help students and graduates explore careers,
build learning plans and prepare for interviews.

## Features
- `/career <job>`: career outlook until 2035 (automation risk, growing skills)
- `/roadmap <job>`: learning roadmap with training and project ideas
- `/interview <job>`: interview questions, adapted to your CV if you sent one
- `/cv`: send your CV as PDF, DOCX or pasted text to get feedback (skills extracted with PyPDF2 / python-docx)
- `/match`: job and internship types that fit your CV (suggestions, not real listings)
- `/quiz`: small career game, one point per correct answer
- Free messages: conversation with a short memory
- Messages, CVs and scores are saved locally with TinyDB

## Setup
1. Install Python 3.10+.
2. Create a virtual environment: `python -m venv bot_env`
3. Activate it.
4. Install dependencies: `pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and add your Telegram bot token and OpenAI API key.
6. Run: `python kac_bot.py`

## Notes
- The bot does not connect to live job-listing APIs.
- Scanned PDFs (images) cannot be read, only PDFs with real text.
- Never commit `.env` or credentials.

## Tech stack
Python, python-telegram-bot, OpenAI API, TinyDB, PyPDF2, python-docx, python-dotenv

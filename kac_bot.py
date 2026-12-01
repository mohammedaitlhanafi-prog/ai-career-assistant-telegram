import os
import logging
from io import BytesIO

from dotenv import load_dotenv
from tinydb import TinyDB, Query
from telegram import Update
from telegram.ext import (Application, CommandHandler, MessageHandler,
                          ContextTypes, filters)
from openai import OpenAI
from PyPDF2 import PdfReader
from docx import Document

load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

db = TinyDB("kac_db.json")
profiles = db.table("profiles")      # CV text of each user
scores = db.table("scores")          # points of the career game
client = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None
logging.basicConfig(level=logging.INFO)

# short history per user (kept in memory only)
history = {}
MAX_HISTORY = 6

SYSTEM = """You are an AI Career Assistant. Help students and graduates explore careers,
skills, job preparation and career trends through 2035. Be clear and practical.
Do not claim to have searched live job listings."""


async def ask_ai(prompt, user_id=None):
    if not client:
        return "OpenAI API key is not configured. Add it to your .env file."
    messages = [{"role": "system", "content": SYSTEM}]
    if user_id is not None:
        messages += history.get(user_id, [])
    messages.append({"role": "user", "content": prompt})
    try:
        r = client.chat.completions.create(model=MODEL, messages=messages, max_tokens=900)
        answer = r.choices[0].message.content or "No response."
    except Exception as e:
        logging.exception(e)
        return "AI request failed. Check your API key and connection."

    if user_id is not None:
        h = history.setdefault(user_id, [])
        h.append({"role": "user", "content": prompt})
        h.append({"role": "assistant", "content": answer})
        history[user_id] = h[-MAX_HISTORY:]
    return answer


def read_pdf(data):
    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def read_docx(data):
    doc = Document(BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs)


def save_cv(user_id, text):
    q = Query()
    profiles.upsert({"user_id": user_id, "cv": text[:6000]}, q.user_id == user_id)


def get_cv(user_id):
    q = Query()
    res = profiles.get(q.user_id == user_id)
    return res["cv"] if res else None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to AI Career Assistant.\n\n"
        "/career <job> - career outlook until 2035\n"
        "/roadmap <job> - learning roadmap\n"
        "/interview <job> - interview questions\n"
        "/cv - send your CV (text, PDF or DOCX) for feedback\n"
        "/match - job types that fit your CV\n"
        "/quiz - career game\n"
        "Or just send me a message.")


async def career(update, context):
    job = " ".join(context.args)
    if not job:
        await update.message.reply_text("Usage: /career data scientist")
        return
    prompt = (f"Give a career outlook for '{job}' until 2035: automation risk, "
              "skills that will grow, and skills that may disappear.")
    await update.message.reply_text(await ask_ai(prompt))


async def roadmap(update, context):
    job = " ".join(context.args)
    if not job:
        await update.message.reply_text("Usage: /roadmap machine learning engineer")
        return
    prompt = (f"Create a structured learning roadmap to become a '{job}': "
              "skills, training, and 3 project ideas.")
    await update.message.reply_text(await ask_ai(prompt))


async def interview(update, context):
    job = " ".join(context.args)
    cv_text = get_cv(update.effective_user.id)
    if not job:
        await update.message.reply_text("Usage: /interview data engineer")
        return
    prompt = f"Generate 6 interview questions with short tips for a '{job}' position."
    if cv_text:
        prompt += f"\nAdapt them to this candidate profile:\n{cv_text}"
    await update.message.reply_text(await ask_ai(prompt))


async def cv(update, context):
    await update.message.reply_text(
        "Send your CV as a PDF, a DOCX file, or paste the text here.")


async def match(update, context):
    cv_text = get_cv(update.effective_user.id)
    if not cv_text:
        await update.message.reply_text("Send your CV first with /cv.")
        return
    prompt = ("From this CV, suggest 5 internship or job types that fit the profile, "
              "with a short reason and the skills to improve for each one. "
              "These are suggestions, not real listings.\n\n" + cv_text)
    await update.message.reply_text(await ask_ai(prompt))


async def quiz(update, context):
    user_id = update.effective_user.id
    prompt = ("Ask me ONE multiple-choice question (A, B, C) about careers in data and AI. "
              "Do not give the answer yet.")
    await update.message.reply_text(await ask_ai(prompt, user_id))
    context.user_data["quiz"] = True


async def handle_document(update, context):
    doc = update.message.document
    name = (doc.file_name or "").lower()
    if not (name.endswith(".pdf") or name.endswith(".docx")):
        await update.message.reply_text("Please send a PDF or DOCX file.")
        return
    f = await doc.get_file()
    data = bytes(await f.download_as_bytearray())
    try:
        text = read_pdf(data) if name.endswith(".pdf") else read_docx(data)
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text("I could not read this file.")
        return
    if not text.strip():
        await update.message.reply_text("No text found in the file (scanned PDF?).")
        return
    save_cv(update.effective_user.id, text)
    prompt = ("Analyze this CV: extract the main skills, then give strengths, "
              "weaknesses and 3 concrete improvements.\n\n" + text[:6000])
    await update.message.reply_text(await ask_ai(prompt))


async def message(update, context):
    user_id = update.effective_user.id
    txt = update.message.text
    db.insert({"user_id": user_id, "message": txt})

    # answer of the quiz game
    if context.user_data.get("quiz"):
        context.user_data["quiz"] = False
        prompt = (f"My answer to your last question is: {txt}. Say if it is correct, "
                  "explain briefly, and end with 'CORRECT' or 'WRONG' on the last line.")
        answer = await ask_ai(prompt, user_id)
        if answer.strip().upper().endswith("CORRECT"):
            q = Query()
            old = scores.get(q.user_id == user_id)
            points = (old["points"] if old else 0) + 1
            scores.upsert({"user_id": user_id, "points": points}, q.user_id == user_id)
            answer += f"\n\nScore: {points} point(s). Send /quiz to continue."
        await update.message.reply_text(answer)
        return

    # long text is considered as a CV pasted by the user
    if len(txt) > 800:
        save_cv(user_id, txt)
    await update.message.reply_text(await ask_ai(txt, user_id))


def main():
    if not TOKEN:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in .env")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("career", career))
    app.add_handler(CommandHandler("roadmap", roadmap))
    app.add_handler(CommandHandler("interview", interview))
    app.add_handler(CommandHandler("cv", cv))
    app.add_handler(CommandHandler("match", match))
    app.add_handler(CommandHandler("quiz", quiz))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    app.run_polling()


if __name__ == "__main__":
    main()

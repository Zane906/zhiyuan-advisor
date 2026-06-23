# -*- coding: utf-8 -*-
"""Flask server for ZhiYuan Advisor - DeepSeek powered college application AI"""

import os
import json
import uuid
import threading
from datetime import datetime
import sys
from werkzeug.middleware.proxy_fix import ProxyFix
from flask import Flask, request, jsonify, session, render_template, Response

from college_data import db, CollegeDatabase
from deepseek_client import chat_with_deepseek, SYSTEM_PROMPT, get_api_key

_BASE = sys._MEIPASS if getattr(sys, "_MEIPASS", False) else os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__,
    template_folder=os.path.join(_BASE, "templates"),
    static_folder=os.path.join(_BASE, "static"))
app.secret_key = os.environ.get("FLASK_SECRET", "zhiyuan-advisor-secret-key-2025")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# In-memory session storage for conversations
conversations: dict = {}
lock = threading.Lock()


def get_or_create_conversation(session_id: str) -> list:
    """Get or create conversation history for a session"""
    with lock:
        if session_id not in conversations:
            conversations[session_id] = []
        return conversations[session_id]


def build_messages(history: list, user_message: str, context_data: str = "") -> list:
    """Build message list for DeepSeek API"""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Add database context if available
    if context_data:
        context_msg = f"以下是数据库提供的参考数据，请基于这些真实数据回答：\n\n{context_data}"
        messages.append({"role": "system", "content": context_msg})

    # Add conversation history
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append({"role": "user", "content": user_message})
    return messages


def extract_user_info(history: list) -> dict:
    """Try to extract known user info from conversation history"""
    info = {"province": "", "track": "", "score": 0}
    full_text = " ".join(m.get("content", "") for m in history if m.get("role") == "user")

    # Try to extract province
    provinces = db.get_all_provinces()
    for p in provinces:
        if p in full_text:
            info["province"] = p
            break

    # Try to extract track
    if "物理" in full_text:
        info["track"] = "物理类"
    elif "历史" in full_text:
        info["track"] = "历史类"
    elif "理科" in full_text:
        info["track"] = "物理类"
    elif "文科" in full_text:
        info["track"] = "历史类"

    # Try to extract score
    import re
    scores = re.findall(r"(\d{3})[\s分]*", full_text)
    for s in scores:
        num = int(s)
        if 200 <= num <= 750:
            info["score"] = max(info["score"], num)

    return info


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.json
    session_id = data.get("session_id", request.remote_addr)
    user_message = data.get("message", "")

    if not user_message.strip():
        return jsonify({"error": "Message is empty"}), 400

    # Check API key
    api_key = get_api_key()
    if not api_key:
        return jsonify({"error": "请先在 .env 文件中配置 DEEPSEEK_API_KEY"}), 400

    # Get or create conversation history
    history = get_or_create_conversation(session_id)

    # Extract user info and get database context
    info = extract_user_info(history + [{"role": "user", "content": user_message}])
    context_data = ""
    if info["province"] and info["track"] and info["score"] > 0:
        context_data = db.get_system_context(
            province=info["province"],
            track=info["track"],
            score=info["score"]
        )

    # Build messages
    messages = build_messages(history, user_message, context_data)

    # Call DeepSeek API
    result = chat_with_deepseek(messages, api_key=api_key)

    if "error" in result:
        return jsonify({"error": result["error"]}), 500

    try:
        content = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        return jsonify({"error": "Unexpected API response format"}), 500

    # Update conversation history
    with lock:
        history.append({"role": "user", "content": user_message})
        history.append({"role": "assistant", "content": content})
        # Keep last 20 messages to avoid blowing context
        if len(history) > 20:
            conversations[session_id] = history[-20:]

    return jsonify({
        "content": content,
        "model": result.get("model", "deepseek-chat"),
    })


@app.route("/api/provinces")
def get_provinces():
    return jsonify(db.get_all_provinces())


@app.route("/api/universities")
def get_universities():
    return jsonify(db.get_all_universities(200))


@app.route("/api/university/<univ_id>")
def get_university(univ_id):
    univ = db.get_university(univ_id)
    if not univ:
        return jsonify({"error": "Not found"}), 404
    return jsonify(univ)


@app.route("/api/search", methods=["GET"])
def search_universities():
    keyword = request.args.get("q", "")
    tier = request.args.get("tier", "")
    province = request.args.get("province", "")
    results = db.search_universities(keyword=keyword, tier=tier, province=province)
    return jsonify(results)


@app.route("/api/scores", methods=["GET"])
def query_scores():
    province = request.args.get("province", "")
    track = request.args.get("track", "")
    year = int(request.args.get("year", 2024))
    if not province or not track:
        return jsonify({"error": "province and track required"}), 400
    return jsonify(db.query_scores(province, track, year))


@app.route("/api/recommend", methods=["GET"])
def recommend():
    score = int(request.args.get("score", 0))
    province = request.args.get("province", "")
    track = request.args.get("track", "")
    year = int(request.args.get("year", 2024))
    if not score or not province or not track:
        return jsonify({"error": "score, province and track required"}), 400
    return jsonify(db.get_recommendations(score, province, track, year))


@app.route("/api/reset", methods=["POST"])
def reset_conversation():
    session_id = request.json.get("session_id", request.remote_addr)
    with lock:
        if session_id in conversations:
            del conversations[session_id]
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    api_key = get_api_key()
    if api_key:
        print(f"DeepSeek API key found: {api_key[:8]}...")
    else:
        print("WARNING: No DeepSeek API key found!")
        print("Create a .env file with: DEEPSEEK_API_KEY=your_key_here")
    print(f"Database loaded: {len(db._data["universities"])} universities, {len(db.get_all_provinces())} provinces")
    print(f"Starting server at http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)




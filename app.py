from flask import Flask, request, jsonify, render_template
from groq import Groq
import json
import uuid
from datetime import datetime
import os
from dotenv import load_dotenv

app = Flask(__name__)

# Load env
load_dotenv()

# Groq client
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Storage
all_chats = {}
current_chat_id = None

# Memory
global_user_profile = {
    "name": None,
    "preferences": {},
    "important_facts": []
}

# ---------------- CHAT ---------------- #

def create_new_chat():
    chat_id = str(uuid.uuid4())[:8]

    all_chats[chat_id] = {
        "id": chat_id,
        "title": "New Chat",
        "created_at": datetime.now().isoformat(),
        "last_updated": datetime.now().isoformat(),
        "messages": [],
        "working_conversation": [],
        "message_count": 0
    }

    return chat_id


def generate_chat_title(messages):
    if messages:
        msg = messages[0]["content"]
        return msg[:50] + "..." if len(msg) > 50 else msg
    return "New Chat"


# ---------------- MEMORY ---------------- #

def extract_user_info(user_message):
    global global_user_profile

    user_lower = user_message.lower()

    if ("my name is" in user_lower or "i am" in user_lower) and not global_user_profile["name"]:
        words = user_message.split()
        for i, word in enumerate(words):
            if word.lower() in ["is", "am"] and i + 1 < len(words):
                name = words[i + 1].strip(".,!?")
                if name.isalpha():
                    global_user_profile["name"] = name
                    global_user_profile["important_facts"].append(f"User name is {name}")
                    break


def create_enhanced_system_prompt():
    prompt = """You are a helpful AI assistant with memory.

RESPONSE STYLE:
- Give detailed, well-structured answers
- Explain step-by-step
- Use examples
- Write at least 5-8 sentences

INSTRUCTIONS:
- Be clear and helpful
- Avoid short answers
- Be conversational

MEMORY:"""

    if global_user_profile["name"]:
        prompt += f"\nUser name: {global_user_profile['name']}"

    if global_user_profile["important_facts"]:
        prompt += f"\nFacts: {'; '.join(global_user_profile['important_facts'][-5:])}"

    return prompt


# ---------------- ROUTES ---------------- #

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/ask", methods=["POST"])
def ask():
    global current_chat_id

    try:
        data = request.get_json() or {}
        user_message = data.get("message", "").strip()

        if not user_message:
            return jsonify({"response": "Please enter a message"})

        # Ensure chat exists
        if not current_chat_id or current_chat_id not in all_chats:
            current_chat_id = create_new_chat()

        chat = all_chats[current_chat_id]

        # Save original message
        user_msg_data = {
            "role": "user",
            "content": user_message,
            "timestamp": datetime.now().isoformat()
        }

        chat["messages"].append(user_msg_data)

        # 🔥 Enhanced message for AI
        chat["working_conversation"].append({
            "role": "user",
            "content": user_message + "\n\nExplain in detail with examples in 5-8 sentences."
        })

        # Keep last 20 messages
        if len(chat["working_conversation"]) > 20:
            chat["working_conversation"] = chat["working_conversation"][-20:]

        # Set title
        if len([m for m in chat["messages"] if m["role"] == "user"]) == 1:
            chat["title"] = generate_chat_title([user_msg_data])

        # Extract memory
        extract_user_info(user_message)

        # System prompt
        system_prompt = create_enhanced_system_prompt()

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(chat["working_conversation"])

        # 🔥 GROQ CALL
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=messages,
            max_tokens=500,
            temperature=0.7
        )

        ai_reply = response.choices[0].message.content.strip()

        # Save AI reply
        chat["messages"].append({
            "role": "assistant",
            "content": ai_reply,
            "timestamp": datetime.now().isoformat()
        })

        chat["working_conversation"].append({
            "role": "assistant",
            "content": ai_reply
        })

        chat["message_count"] = len(chat["messages"])
        chat["last_updated"] = datetime.now().isoformat()

        return jsonify({
            "response": ai_reply,
            "chat_id": current_chat_id
        })

    except Exception as e:
        print("ERROR:", str(e))
        return jsonify({"response": "Error: " + str(e)})


@app.route("/new_chat", methods=["POST"])
def new_chat():
    global current_chat_id
    current_chat_id = create_new_chat()
    return jsonify({"chat_id": current_chat_id})


@app.route("/get_chats", methods=["GET"])
def get_chats():
    return jsonify({"chats": list(all_chats.values())})


# ---------------- RUN ---------------- #

if __name__ == "__main__":
    if not all_chats:
        current_chat_id = create_new_chat()

    app.run(host="0.0.0.0", port=5000, debug=True)

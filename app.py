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

# Global memory
global_user_profile = {
    "name": None,
    "preferences": {},
    "important_facts": []
}


# ---------------- CHAT MANAGEMENT ---------------- #

def create_new_chat():
    chat_id = str(uuid.uuid4())[:8]

    chat_data = {
        "id": chat_id,
        "title": "New Chat",
        "created_at": datetime.now().isoformat(),
        "last_updated": datetime.now().isoformat(),
        "messages": [],
        "working_conversation": [],
        "message_count": 0
    }

    all_chats[chat_id] = chat_data
    return chat_id


def generate_chat_title(messages):
    if len(messages) >= 1:
        msg = messages[0]["content"]
        return msg[:50] + "..." if len(msg) > 50 else msg
    return "New Chat"


# ---------------- MEMORY ---------------- #

def extract_user_info(user_message):
    global global_user_profile

    user_lower = user_message.lower()

    if ("my name is" in user_lower or "i am" in user_lower):
        words = user_message.split()
        for i, word in enumerate(words):
            if word.lower() in ["is", "am"] and i + 1 < len(words):
                name = words[i + 1].strip(".,!?")
                if name.isalpha():
                    global_user_profile["name"] = name
                    global_user_profile["important_facts"].append(f"User name is {name}")
                    break


def create_enhanced_system_prompt(user_message):
    """Dynamic prompt"""

    if any(word in user_message.lower() for word in ["short", "brief"]):
        style = "Give a short answer in 1-2 lines."
    else:
        style = """Give detailed, structured answers.
- Explain step-by-step
- Use examples
- Be clear and helpful
"""

    prompt = f"""You are an advanced AI assistant.

RESPONSE STYLE:
{style}

INSTRUCTIONS:
- Always be helpful
- Avoid very short answers unless asked
- Be conversational

MEMORY:"""

    if global_user_profile["name"]:
        prompt += f"\nUser name: {global_user_profile['name']} (use naturally)"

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

    data = request.get_json()
    user_message = data.get("message", "").strip()

    if not user_message:
        return jsonify({"response": "Please say something!"})

    # Ensure chat exists
    if not current_chat_id or current_chat_id not in all_chats:
        current_chat_id = create_new_chat()

    chat = all_chats[current_chat_id]

    # Save user message
    chat["messages"].append({
        "role": "user",
        "content": user_message,
        "timestamp": datetime.now().isoformat()
    })

    # Extract memory
    extract_user_info(user_message)

    # Enhance message for better answers
    enhanced_message = user_message + "\n\nExplain in detail with examples."

    chat["working_conversation"].append({
        "role": "user",
        "content": enhanced_message
    })

    # Keep last 20 messages
    if len(chat["working_conversation"]) > 20:
        chat["working_conversation"] = chat["working_conversation"][-20:]

    # System prompt
    system_prompt = create_enhanced_system_prompt(user_message)

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": "Always give clear and detailed answers."}
    ]

    messages.extend(chat["working_conversation"])

    # 🔥 GROQ CALL
    response = client.chat.completions.create(
        model="llama3-70b-8192",
        messages=messages,
        max_tokens=800,
        temperature=0.7
    )

    ai_reply = response.choices[0].message.content.strip()

    # Save AI response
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

from flask import Flask, render_template, request, jsonify
import requests

app = Flask(__name__)

RASA_URL = "http://localhost:5005/webhooks/rest/webhook"


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/send_message", methods=["POST"])
def send_message():
    user_message = request.json.get("message")
    payload = {"sender": "user", "message": user_message}

    try:
        response = requests.post(RASA_URL, json=payload).json()
        if response:
            bot_reply = response[0].get("text", "")
        else:
            bot_reply = "No response from bot."
        return jsonify({"reply": bot_reply})

    except Exception as e:
        return jsonify({"reply": f"Error: {e}"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)

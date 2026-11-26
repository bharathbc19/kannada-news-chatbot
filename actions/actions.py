'''
from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
import requests
import wikipedia
from googletrans import Translator
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# --- CONFIGURE THIS ---
# Your real GNews API key:
NEWS_API_KEY = "bfe425197d7561eb450d19bc9e78db0a"
NEWS_BASE_URL = "https://gnews.io/api/v4/top-headlines"
# -----------------------

translator = Translator()


def detect_kannada(text: str) -> bool:
    """Return True if text contains Kannada characters."""
    return any("\u0C80" <= ch <= "\u0CFF" for ch in text)


def translate_to_kn(text: str) -> str:
    """Translate text (usually English) into Kannada. Falls back to original text if translator fails."""
    if not text:
        return ""
    try:
        return translator.translate(text, dest="kn").text
    except Exception as e:
        logger.warning("Translation failed: %s", e)
        return text  # fallback


class ActionSmartQueryHandler(Action):
    def name(self):
        return "action_smart_query_handler"

    def is_news_query(self, query: str) -> bool:
        news_keywords = [
            "news", "headline", "today", "update", "latest", "breaking",
            "ಸುದ್ದಿ", "ನ್ಯೂಸ್", "ಅಪ್ಡೇಟ್"
        ]
        q = (query or "").lower()
        return any(kw in q for kw in news_keywords)

    def detect_category(self, query: str) -> Optional[str]:
        """Return a topic accepted by GNews (sports, technology, business, world, nation) or None."""
        q = (query or "").lower()
        if "sports" in q or "ಕ್ರೀಡೆ" in q or "ಕ್ರಿಕೆಟ್" in q:
            return "sports"
        if "tech" in q or "technology" in q or "ತಂತ್ರಜ್ಞಾನ" in q:
            return "technology"
        if "business" in q or "ವ್ಯಾಪಾರ" in q or "ಆರ್ಥಿಕ" in q:
            return "business"
        if "politic" in q or "ರಾಜಕೀಯ" in q:
            return "politics"
        return None

    def fetch_news(self, lang: str = "kn", query: Optional[str] = None) -> str:
        """Fetch news from GNews and return Kannada string."""
        if not NEWS_API_KEY:
            return "ಸುದ್ದಿ API ಕೀ ಸರಿಹೊಂದಿಸಲ್ಪಟ್ಟಿಲ್ಲ. ದಯವಿಟ್ಟು `NEWS_API_KEY` ಅನ್ನು actions/actions.py ನಲ್ಲಿ ಸೆಟ್ ಮಾಡಿ."

        params = {
            "country": "in",
            "lang": "en",  # fetch English — we'll translate to Kannada
            "max": 5,
            "apikey": NEWS_API_KEY  # ✅ fixed parameter name
        }

        topic = self.detect_category(query or "")
        if topic:
            params["topic"] = topic

        if query and not self.is_news_query(query):
            params["q"] = query

        try:
            resp = requests.get(NEWS_BASE_URL, params=params, timeout=10)
            if resp.status_code != 200:
                logger.warning("News API non-200: %s - %s", resp.status_code, resp.text)
                return "ಈಗ ಸುದ್ದಿ ತರುವಲ್ಲಿ ಸಮಸ್ಯೆ ಇದೆ (API error)."

            data = resp.json()
            articles = data.get("articles", [])

            if not articles:
                return "ಈಗ ಸುದ್ದಿ ಲಭ್ಯವಿಲ್ಲ."

            msg_lines = ["🗞️ ಇತ್ತೀಚಿನ ಸುದ್ದಿ:\n"]

            for i, art in enumerate(articles[:3], start=1):
                title = art.get("title", "") or ""
                desc = art.get("description", "") or ""
                source = art.get("source", {}).get("name", "ಅಪರಿಚಿತ ಮೂಲ")
                url = art.get("url", "")

                # Translate title/desc to Kannada
                title_kn = translate_to_kn(title)
                desc_kn = translate_to_kn(desc) if desc else ""

                item = f"{i}. {title_kn}"
                if desc_kn:
                    item += f"\n{desc_kn}"
                item += f"\n🕒 ಮೂಲ: {source}"
                if url:
                    item += f"\n🔗 {url}"
                msg_lines.append(item + "\n")

            return "\n".join(msg_lines).strip()

        except Exception as e:
            logger.exception("fetch_news error")
            return f"ಸುದ್ದಿ ತರಲು ತೊಂದರೆ: {e}"

    def fetch_wikipedia(self, query: str) -> str:
        """Fetch English Wikipedia summary and translate to Kannada."""
        try:
            if not query:
                return "ದಯವಿಟ್ಟು ವಿಷಯವನ್ನು ನಮೂದಿಸಿ."
            wikipedia.set_lang("en")
            summary = wikipedia.summary(query, sentences=2)
            page = wikipedia.page(query, auto_suggest=False)
            url = page.url
            title_kn = translate_to_kn(page.title)
            summary_kn = translate_to_kn(summary)
            return f"🧠 {title_kn}\nℹ️ {summary_kn}\n🔗 ಮೂಲ: {url}"
        except wikipedia.exceptions.DisambiguationError as e:
            opts_kn = [translate_to_kn(o) for o in e.options[:5]]
            return "ಹೆಚ್ಚು ಫಲಿತಾಂಶಗಳು ಕಂಡುಬಂದಿವೆ: " + ", ".join(opts_kn)
        except wikipedia.exceptions.PageError:
            return "ಕ್ಷಮಿಸಿ, ಆ ವಿಷಯದ ಬಗ್ಗೆ ಮಾಹಿತಿ ಸಿಕ್ಕಿಲ್ಲ."
        except Exception as e:
            logger.exception("wiki error")
            return f"Wiki ಪಡೆಯಲು ದೋಷ: {e}"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: dict):
        query = (tracker.latest_message.get("text") or "").strip()
        if not query:
            dispatcher.utter_message(text="ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ನಮೂದಿಸಿ.")
            return []

        if self.is_news_query(query):
            result = self.fetch_news(lang="kn", query=query)
        else:
            result = self.fetch_wikipedia(query)

        dispatcher.utter_message(text=result)
        return []
'''
# actions/actions.py

from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
import requests
import wikipedia
from googletrans import Translator
import logging
import random
from typing import Optional  # ✅ FIXED: import added

logger = logging.getLogger(__name__)

# --- CONFIG ---
NEWS_API_KEY = "bfe425197d7561eb450d19bc9e78db0a"
NEWS_BASE_URL = "https://gnews.io/api/v4/search"
# --------------

translator = Translator()
recent_articles = []  # store recent URLs to avoid repetition


def detect_kannada(text: str) -> bool:
    """Check if text contains Kannada characters."""
    return any("\u0C80" <= ch <= "\u0CFF" for ch in text)


def translate_to_kn(text: str) -> str:
    """Translate English text to Kannada."""
    if not text:
        return ""
    try:
        return translator.translate(text, dest="kn").text
    except Exception as e:
        logger.warning(f"Translation failed: {e}")
        return text


class ActionSmartQueryHandler(Action):
    def name(self):
        return "action_smart_query_handler"

    def is_news_query(self, query: str) -> bool:
        keywords = [
            "news", "headline", "update", "latest", "breaking",
            "ಸುದ್ದಿ", "ನ್ಯೂಸ್", "ಅಪ್ಡೇಟ್"
        ]
        q = (query or "").lower()
        return any(kw in q for kw in keywords)

    def detect_category(self, query: str) -> Optional[str]:
        q = (query or "").lower()
        if "sports" in q or "ಕ್ರೀಡೆ" in q:
            return "sports"
        if "tech" in q or "technology" in q or "ತಂತ್ರಜ್ಞಾನ" in q:
            return "technology"
        if "business" in q or "ವ್ಯಾಪಾರ" in q:
            return "business"
        if "politic" in q or "ರಾಜಕೀಯ" in q:
            return "politics"
        if "world" in q or "ವಿಶ್ವ" in q:
            return "world"
        return None

    def fetch_news(self, lang: str = "kn", query: Optional[str] = None) -> str:
        """Fetch Kannada-translated random fresh news."""
        if not NEWS_API_KEY:
            return "ಸುದ್ದಿ API ಕೀ ಸರಿಯಾಗಿ ಸೇರಿಸಲಾಗಿಲ್ಲ."

        global recent_articles

        random_words = ["India", "Bengaluru", "politics", "technology", "sports", "economy", "health"]
        base_query = query if query else random.choice(random_words)

        params = {
            "q": base_query,
            "lang": "en",
            "country": "in",
            "max": 10,
            "apikey": NEWS_API_KEY
        }

        topic = self.detect_category(query or "")
        if topic:
            params["q"] = topic

        try:
            resp = requests.get(NEWS_BASE_URL, params=params, timeout=10)
            if resp.status_code != 200:
                logger.warning(f"News API error {resp.status_code}: {resp.text}")
                return "ಈಗ ಸುದ್ದಿ ತರುವಲ್ಲಿ ಸಮಸ್ಯೆ ಇದೆ (API error)."

            data = resp.json()
            articles = data.get("articles", [])
            if not articles:
                return "ಈಗ ಸುದ್ದಿ ಲಭ್ಯವಿಲ್ಲ."

            # Avoid repetition
            articles = [a for a in articles if a.get("url") not in recent_articles]
            if len(articles) < 3:
                recent_articles = []
                articles = data.get("articles", [])

            random.shuffle(articles)
            selected = articles[:3]
            recent_articles += [a.get("url") for a in selected]
            recent_articles = recent_articles[-15:]

            msg_lines = ["🗞️ ಇತ್ತೀಚಿನ ಸುದ್ದಿ:\n"]
            for i, art in enumerate(selected, start=1):
                title = art.get("title", "") or ""
                desc = art.get("description", "") or ""
                source = art.get("source", {}).get("name", "ಅಪರಿಚಿತ ಮೂಲ")
                url = art.get("url", "")

                title_kn = translate_to_kn(title)
                desc_kn = translate_to_kn(desc) if desc else ""

                msg = f"{i}. {title_kn}"
                if desc_kn:
                    msg += f"\n{desc_kn}"
                msg += f"\n🕒 ಮೂಲ: {source}"
                if url:
                    msg += f"\n🔗 {url}\n"
                msg_lines.append(msg)

            return "\n".join(msg_lines).strip()

        except Exception as e:
            logger.exception("fetch_news error")
            return f"ಸುದ್ದಿ ತರಲು ತೊಂದರೆ: {e}"

    def fetch_wikipedia(self, query: str) -> str:
        """Fetch English Wikipedia summary and translate to Kannada."""
        try:
            if not query:
                return "ದಯವಿಟ್ಟು ವಿಷಯವನ್ನು ನಮೂದಿಸಿ."
            wikipedia.set_lang("en")
            summary = wikipedia.summary(query, sentences=2)
            page = wikipedia.page(query, auto_suggest=False)
            url = page.url
            title_kn = translate_to_kn(page.title)
            summary_kn = translate_to_kn(summary)
            return f"🧠 {title_kn}\nℹ️ {summary_kn}\n🔗 ಮೂಲ: {url}"
        except wikipedia.exceptions.DisambiguationError as e:
            opts_kn = [translate_to_kn(o) for o in e.options[:5]]
            return "ಹೆಚ್ಚು ಫಲಿತಾಂಶಗಳು ಕಂಡುಬಂದಿವೆ: " + ", ".join(opts_kn)
        except wikipedia.exceptions.PageError:
            return "ಕ್ಷಮಿಸಿ, ಆ ವಿಷಯದ ಬಗ್ಗೆ ಮಾಹಿತಿ ಸಿಕ್ಕಿಲ್ಲ."
        except Exception as e:
            logger.exception("wiki error")
            return f"Wiki ಪಡೆಯಲು ದೋಷ: {e}"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: dict):
        query = (tracker.latest_message.get("text") or "").strip()

        if not query:
            dispatcher.utter_message(text="ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ನಮೂದಿಸಿ.")
            return []

        if self.is_news_query(query):
            result = self.fetch_news(lang="kn", query=query)
        else:
            result = self.fetch_wikipedia(query)

        dispatcher.utter_message(text=result)
        return []

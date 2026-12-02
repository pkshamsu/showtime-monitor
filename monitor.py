import os
import re
import json
import smtplib
from email.mime.text import MIMEText
from playwright.sync_api import sync_playwright

TARGET_URL = os.environ.get(
    "TARGET_URL",
    "https://www.pvrcinemas.com/moviesessions/Bengaluru/DUNE-PART-TWO/27274"
)
EMAIL_SENDER = os.environ.get("EMAIL_SENDER")
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD")
EMAIL_RECEIVER = os.environ.get("EMAIL_RECEIVER")
SNAPSHOT_FILE = "snapshot.txt"


def fetch_showtimes(url):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = context.new_page()
        page.goto(url, wait_until="networkidle", timeout=60000)

        # Wait for showtime elements or cinema listings to render
        page.wait_for_timeout(5000)

        # Extract clean visible text from the main page body
        body_text = page.inner_text("body")
        browser.close()

    # Filter lines to capture cinema names, dates, formats (IMAX, 2D, etc.), and show times (e.g., 10:30 AM)
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    
    # Keep relevant showtime lines (times, PVR/INOX theatre names, dates, formats)
    time_pattern = re.compile(r"\b\d{1,2}:\d{2}\s*(AM|PM)\b", re.IGNORECASE)
    date_pattern = re.compile(r"\b(MON|TUE|WED|THU|FRI|SAT|SUN|TODAY|TOMORROW|\d{1,2}\s+(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC))\b", re.IGNORECASE)
    
    relevant_items = []
    for line in lines:
        if (
            time_pattern.search(line)
            or date_pattern.search(line)
            or any(k in line.upper() for k in ["PVR", "INOX", "IMAX", "4DX", "PXL", "GOLD", "SCREEN", "BENGALURU"])
        ):
            relevant_items.append(line)

    # Deduplicate while preserving order
    seen = set()
    unique_items = []
    for item in relevant_items:
        if item not in seen:
            seen.add(item)
            unique_items.append(item)

    return unique_items


def send_email(subject, body):
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = EMAIL_SENDER
    msg["To"] = EMAIL_RECEIVER

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(EMAIL_SENDER, EMAIL_PASSWORD)
        server.sendmail(EMAIL_SENDER, EMAIL_RECEIVER, msg.as_string())


def main():
    current_items = fetch_showtimes(TARGET_URL)

    previous_items = []
    if os.path.exists(SNAPSHOT_FILE):
        with open(SNAPSHOT_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if content:
                try:
                    previous_items = json.loads(content)
                except json.JSONDecodeError:
                    previous_items = content.splitlines()

    # Check specifically for newly added shows/lines
    added_items = [item for item in current_items if item not in previous_items]

    # Save the latest state
    with open(SNAPSHOT_FILE, "w", encoding="utf-8") as f:
        json.dump(current_items, f, indent=2, ensure_ascii=False)

    if added_items and previous_items:
        added_summary = "\n".join(f"• {item}" for item in added_items)
        print(f"New shows/updates detected:\n{added_summary}")
        send_email(
            subject="🎬 New Showtime Added: Dune: Part Two (PVR Bengaluru)",
            body=(
                f"New showtimes or theatres were just added on PVR Cinemas:\n\n"
                f"{added_summary}\n\n"
                f"Book here: {TARGET_URL}"
            )
        )
    elif not previous_items:
        print(f"Initial snapshot saved with {len(current_items)} entries.")
    else:
        print("No new shows added.")


if __name__ == "__main__":
    main()

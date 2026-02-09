"""
Facebook Ad Scraper - Web GUI Server
=====================================
Flask-based web application for scraping Facebook Ad Library.
Provides a GUI interface with real-time progress updates.
"""

from flask import Flask, render_template, jsonify, request
import threading
import time
import os
import json
import csv
import random
import re
from datetime import datetime

# Selenium imports
import undetected_chromedriver as uc
from bs4 import BeautifulSoup

app = Flask(__name__, 
            template_folder='templates',
            static_folder='static')

# Enable template auto-reload (fixes caching issues)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.jinja_env.auto_reload = True

# === Global State ===
scraper_state = {
    "running": False,
    "current": 0,
    "total": 0,
    "message": "Ready",
    "results": [],
    "error": None
}

# === Configuration ===
COOKIE_FILE = "facebook_cookies.json"
CREATIVES_DIR = "creatives"
MAX_SCROLL_ATTEMPTS = 50

# === Cookie Management ===
def save_cookies(driver, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(driver.get_cookies(), f)

def load_cookies(driver, path):
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            cookies = json.load(f)
        for cookie in cookies:
            try:
                driver.add_cookie(cookie)
            except:
                pass
        return True
    except Exception as e:
        print(f"Cookie load error: {e}")
        return False

def is_logged_in(driver):
    return "login" not in driver.current_url.lower()

# === Date Parsing ===
def parse_relative_date(date_str):
    date_str = date_str.replace("Started running on ", "").replace("بدأ تشغيل الإعلان في ", "")
    months_ar = {
        'يناير': 1, 'فبراير': 2, 'مارس': 3, 'أبريل': 4, 'مايو': 5, 'يونيو': 6,
        'يوليو': 7, 'أغسطس': 8, 'سبتمبر': 9, 'أكتوبر': 10, 'نوفمبر': 11, 'ديسمبر': 12
    }
    current_date = datetime.now()
    d_obj = None
    try:
        for ar_month, num in months_ar.items():
            if ar_month in date_str:
                parts = date_str.split()
                if len(parts) >= 3:
                    day = int(parts[0])
                    year = int(parts[2])
                    d_obj = datetime(year, num, day)
                    break
        if not d_obj:
            for fmt in ["%b %d, %Y", "%d %b %Y", "%Y-%m-%d"]:
                try:
                    d_obj = datetime.strptime(date_str.split("·")[0].strip(), fmt)
                    break
                except ValueError:
                    continue
        if d_obj:
            duration = (current_date - d_obj).days
            return date_str, str(duration)
    except Exception:
        pass
    return date_str, "0"

# === Scraper Engine ===
def setup_driver():
    options = uc.ChromeOptions()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-extensions")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--lang=en")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-software-rasterizer")
    
    # Use_subprocess=True helps avoid some 'disconnected' errors in Flask
    driver = uc.Chrome(options=options, use_subprocess=True)
    return driver


def run_scraper(keyword, country, max_ads):
    """Main scraping function - runs in background thread."""
    global scraper_state
    
    scraper_state["running"] = True
    scraper_state["current"] = 0
    scraper_state["total"] = max_ads
    scraper_state["message"] = "Initializing browser..."
    scraper_state["results"] = []
    scraper_state["error"] = None
    
    driver = None
    try:
        driver = setup_driver()
        time.sleep(2)
        os.makedirs(CREATIVES_DIR, exist_ok=True)
        
        scraper_state["message"] = "Loading Facebook session..."
        driver.get("https://www.facebook.com")
        time.sleep(3)
        
        if not load_cookies(driver, COOKIE_FILE):
            scraper_state["message"] = "⚠️ Please login manually in the browser window, then refresh this page."
            scraper_state["error"] = "LOGIN_REQUIRED"
            time.sleep(60)  # Wait for manual login
            save_cookies(driver, COOKIE_FILE)
        else:
            driver.refresh()
            time.sleep(3)
            if not is_logged_in(driver):
                scraper_state["message"] = "⚠️ Session expired. Please login manually."
                scraper_state["error"] = "LOGIN_REQUIRED"
                time.sleep(60)
                save_cookies(driver, COOKIE_FILE)
        
        from selenium.common.exceptions import InvalidSessionIdException, WebDriverException
        
        scraper_state["message"] = f"Searching for: {keyword}..."
        
        search_url = (
            f"https://www.facebook.com/ads/library/"
            f"?active_status=all&ad_type=all&country={country}"
            f"&q={keyword.replace(' ', '%20')}"
            f"&sort_data[direction]=desc&sort_data[mode]=relevancy_monthly_grouped"
            f"&search_type=keyword_unordered&media_type=all"
        )
        
        driver.get(search_url)
        time.sleep(random.uniform(8, 12))
        
        ads = []
        seen_ads = set()
        scroll_attempts = 0
        
        while len(ads) < max_ads and scroll_attempts < MAX_SCROLL_ATTEMPTS:
            scroll_attempts += 1
            scraper_state["message"] = f"Scrolling... Found {len(ads)}/{max_ads} ads"
            scraper_state["current"] = len(ads)
            
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(5)
            
            soup = BeautifulSoup(driver.page_source, "html.parser")
            blocks = soup.find_all("div", class_=lambda x: x and any(c in x for c in ["xh8yej3", "x1n2onr6"]))
            if not blocks:
                blocks = soup.find_all("div", role="article")
            
            for block in blocks:
                # Critical Scoping Fix: If this block contains other 'ad-like' blocks, 
                # it's a container and we should skip it to avoid media leakage.
                has_child_block = block.find("div", class_=lambda x: x and any(c in str(x) for c in ["xh8yej3", "x1n2onr6"]))
                if has_child_block:
                    continue

                if len(ads) >= max_ads:
                    break
                    
                try:
                    whole_text = block.get_text('\n')
                    
                    # === 1. Page Name (Enhanced Multi-selector) ===
                    page_name = "Unknown Page"
                    
                    # Strategy 1: Look for page link with specific class
                    page_link = block.find("a", class_=lambda x: x and "xt0psk2" in str(x))
                    if page_link:
                        page_name = page_link.get_text(strip=True)
                    
                    # Strategy 2: Find link containing facebook.com/pages or profile
                    if page_name == "Unknown Page":
                        for link in block.find_all("a", href=True):
                            href = link.get("href", "")
                            if "facebook.com" in href and "ads/library" not in href:
                                txt = link.get_text(strip=True)
                                if txt and len(txt) > 2 and len(txt) < 60:
                                    page_name = txt
                                    break
                    
                    # Strategy 3: Look for strong/bold that's not noise
                    if page_name == "Unknown Page":
                        for strong in block.find_all(["strong", "b"]):
                            txt = strong.get_text(strip=True)
                            if txt and len(txt) > 3 and len(txt) < 50:
                                if not any(n in txt for n in ["ID:", "Active", "Inactive", "Library"]):
                                    page_name = txt
                                    break
                    
                    # Filter noise pages
                    noise_pages = ["Log In", "Library Report", "Facebook", "Meta", "تسجيل", 
                                   "Saved searches", "keyword search", "Search", "Apps", 
                                   "Mohamed", "Unknown Page", "غير معروف", "See all"]
                    if page_name in noise_pages or len(page_name) < 3:
                        continue
                    
                    # === 2. Ad ID (Critical for deduplication) ===
                    ad_id = "Unknown"
                    id_match = re.search(r"(?:Library ID|ID):\s*(\d+)", whole_text)
                    if id_match:
                        ad_id = id_match.group(1)
                    else:
                        id_span = block.find("span", string=lambda x: x and "ID:" in str(x))
                        if id_span:
                            nums = re.findall(r"\d{10,}", id_span.get_text())
                            if nums:
                                ad_id = nums[0]
                    
                    if ad_id == "Unknown":
                        continue
                    
                    # Deduplication
                    if ad_id in seen_ads:
                        continue
                    seen_ads.add(ad_id)
                    
                    # === 3. Creative Text (AGGRESSIVE Multi-strategy) ===
                    creative_text = ""
                    all_candidates = []
                    
                    # Strategy 1: Find all divs with dir="auto" - these contain RTL/LTR text
                    for div in block.find_all("div", {"dir": "auto"}):
                        txt = div.get_text(separator="\n", strip=True)
                        if txt and len(txt) > 15:
                            all_candidates.append(txt)
                    
                    # Strategy 2: Find spans with text-rendering classes
                    for span in block.find_all("span", class_=lambda x: x and any(c in str(x) for c in ["x193iq5w", "xdj266r", "x11i5rnm", "x1lliihq"])):
                        txt = span.get_text(separator="\n", strip=True)
                        if txt and len(txt) > 15:
                            all_candidates.append(txt)
                    
                    # Strategy 3: Find any div with substantial text
                    for div in block.find_all("div"):
                        txt = div.get_text(separator="\n", strip=True)
                        # Look for divs with Arabic or marketing-like content
                        if txt and len(txt) > 50 and (
                            any(ord(c) > 0x600 and ord(c) < 0x6FF for c in txt) or  # Arabic chars
                            any(emoji in txt for emoji in ["🔥", "✅", "⏳", "💯", "🎁", "❤", "💰", "🥺", "⏱"])
                        ):
                            all_candidates.append(txt)
                    
                    # Filter and select the BEST candidate (longest meaningful text)
                    noise_keywords = ["Library ID:", "Started running on", "Total active time", 
                                     "See ad details", "Ad details", "Report ad", 
                                     "Platforms", "Active", "Inactive", "Log In",
                                     "All ads from", "See all"]
                    
                    best_text = ""
                    for candidate in all_candidates:
                        # Skip if it's mostly noise
                        noise_score = sum(1 for kw in noise_keywords if kw in candidate)
                        if noise_score > 1:
                            continue
                        # Prefer longer texts with Arabic or emojis
                        if len(candidate) > len(best_text):
                            best_text = candidate
                    
                    # Clean up the selected text
                    if best_text:
                        # Normalize text
                        best_text = best_text.strip()
                        
                        # Remove specific noise phrases
                        noise_phrases = [
                            "Sponsored", "المُموَّل", "Public", "عام", 
                            "Library ID", "Active", "Inactive", "Started running",
                            "See ad details", "Ad details", "Log In", "Sign Up",
                            "About the advertiser", "Business", "Advertising/Marketing",
                            "About ads and data use", "More info", "See more",
                            "Low impression count", "Gifts", "Baby goods", "Kids goods"
                        ]
                        
                        # Apply noise phrases cleaning
                        for phrase in noise_phrases:
                            best_text = re.sub(re.escape(phrase), "", best_text, flags=re.IGNORECASE)
                        
                        # Deduplicate repeated phrases (like repeated "Low impression count")
                        # This splits by newline, removes duplicates while preserving order
                        lines = []
                        seen_lines = set()
                        for line in best_text.split('\n'):
                            stripped_line = line.strip()
                            if not stripped_line:
                                continue
                            if stripped_line.lower() in seen_lines and len(stripped_line) < 30:
                                continue
                            lines.append(stripped_line)
                            seen_lines.add(stripped_line.lower())
                        best_text = "\n\n".join(lines)
                                
                        # Remove ID lines
                        best_text = re.sub(r"(ID:\s*\d+|Library ID:\s*\d+)", "", best_text, flags=re.IGNORECASE)
                        
                        creative_text = best_text.strip()[:1500]
                    
                    # Strategy 4: Last resort - extract from lines
                    if not creative_text or len(creative_text) < 30:
                        lines = whole_text.split('\n')
                        good_lines = []
                        for line in lines:
                            line = line.strip()
                            # Skip short lines and noise
                            if len(line) < 20:
                                continue
                            if any(kw in line for kw in noise_keywords):
                                continue
                            if line == page_name:
                                continue
                            # Keep lines with Arabic or good content
                            if any(ord(c) > 0x600 and ord(c) < 0x6FF for c in line):
                                good_lines.append(line)
                        if good_lines:
                            creative_text = " ".join(good_lines[:5])[:1000]
                    
                    if not creative_text:
                        creative_text = "No Text"

                    
                    # === 4. Headline (Enhanced with Noise Filtering) ===
                    ad_headline = "No Headline"
                    headline_noise = ["ID:", "Library", "Started", "Active", "Inactive", "http",
                                     "keyword search", "Saved searches", "See all", "Facebook",
                                     "Sponsored", "المُموَّل", "Log In", "Platforms", "Report"]
                    
                    # Strategy 1: Look for links with marketing text (often the headline)
                    for link in block.find_all("a", href=True):
                        href = link.get("href", "")
                        if "l.facebook.com" in href or "myeasyorders" in href or ".com" in href:
                            txt = link.get_text(strip=True)
                            if 10 < len(txt) < 100 and not any(n in txt for n in headline_noise):
                                ad_headline = txt
                                break
                    
                    # Strategy 2: Look for styled spans (font-weight)
                    if ad_headline == "No Headline":
                        styled = block.find_all("span", style=lambda x: x and ("bold" in str(x) or "600" in str(x) or "700" in str(x)))
                        for s in styled:
                            txt = s.get_text(strip=True)
                            if 5 < len(txt) < 100 and not any(n in txt for n in headline_noise):
                                ad_headline = txt
                                break
                    
                    # Strategy 3: First meaningful Arabic line
                    if ad_headline == "No Headline":
                        for line in whole_text.split('\n'):
                            line = line.strip()
                            if 10 < len(line) < 100:
                                if any(n in line for n in headline_noise):
                                    continue
                                # Prefer lines with Arabic or emoji
                                if any(ord(c) > 0x600 and ord(c) < 0x6FF for c in line) or any(e in line for e in ["🔥", "✅", "⏳", "💯"]):
                                    ad_headline = line
                                    break
                    
                    # === 5. Media URLs (Images & Videos - Carousel Support) ===
                    media_urls = []
                    seen_urls = set()
                    
                    # Images (Filter out small profile pics)
                    for img in block.find_all("img"):
                        src = img.get("src", "")
                        if src and "scontent" in src and src not in seen_urls:
                            # Skip profile pictures (usually square and small)
                            width = int(img.get("width", 0))
                            height = int(img.get("height", 0))
                            
                            # Skip if very small (likely icon/profile)
                            if 0 < width < 80 or 0 < height < 80:
                                continue
                                
                            # Skip if it looks like a profile picture URL pattern
                            if any(p in src for p in ["p50x50", "p100x100", "p200x200", "p160x160"]):
                                continue
                                
                            media_urls.append(src)
                            seen_urls.add(src)
                    
                    # Videos
                    for video in block.find_all("video"):
                        vid_src = video.get("src") or (video.find("source") and video.find("source").get("src"))
                        if vid_src and vid_src not in seen_urls:
                            media_urls.append(str(vid_src)[:1000]) # Keep longer URLs for videos
                            seen_urls.add(vid_src)
                    
                    # Join all media URLs with a comma
                    img_url = ", ".join(media_urls) if media_urls else ""
                    
                    # === 6. Ad Variations (Creative Usage Count) ===
                    # Extract "X ads use this creative"
                    ad_variations = "1"
                    variations_match = re.search(r'(\d+)\s+ads?\s+use\s+this\s+creative', whole_text, re.IGNORECASE)
                    if variations_match:
                        ad_variations = variations_match.group(1)
                    
                    # === 7. CTA Button (Enhanced with Known CTAs) ===
                    cta_text = "No CTA"
                    
                    # Known CTA buttons (English + Arabic)
                    known_ctas = [
                        # English
                        "Shop Now", "Learn More", "Sign Up", "Book Now", "Download",
                        "Get Offer", "Get Quote", "Contact Us", "Watch More", "Subscribe",
                        "Apply Now", "Send Message", "Get Directions", "Call Now", "Order Now",
                        "See Menu", "Request Time", "Get Showtimes", "Listen Now", "Play Game",
                        # Arabic
                        "تسوق الآن", "اشتري الآن", "اعرف المزيد", "سجل الآن", "احجز الآن",
                        "تحميل", "احصل على العرض", "تواصل معنا", "شاهد المزيد", "اشترك",
                        "قدم الآن", "أرسل رسالة", "اطلب الآن", "اتصل الآن"
                    ]
                    
                    # Strategy 1: Look for CTA in links with external URLs (ONLY known CTAs)
                    for link in block.find_all("a", href=True):
                        href = link.get("href", "")
                        # External links often contain CTAs
                        if "l.facebook.com" in href or "bit.ly" in href:
                            txt = link.get_text(strip=True)
                            if txt:
                                # ONLY accept if it matches a known CTA (skip page names)
                                for cta in known_ctas:
                                    if cta.lower() == txt.lower() or cta.lower() in txt.lower():
                                        # Make sure it's not the page name
                                        if txt.lower() != page_name.lower() and len(txt) < 30:
                                            cta_text = cta
                                            break
                            if cta_text != "No CTA":
                                break
                    
                    # Strategy 2: Look for div buttons
                    if cta_text == "No CTA":
                        for btn in block.find_all("div", role="button"):
                            txt = btn.get_text(strip=True)
                            if txt and 3 < len(txt) < 30:
                                # Skip noise
                                if txt in ["See more", "عرض المزيد", "...", "See ad details"]:
                                    continue
                                for cta in known_ctas:
                                    if cta.lower() in txt.lower():
                                        cta_text = cta
                                        break
                                if cta_text != "No CTA":
                                    break
                    
                    # Strategy 3: Regex for CTA patterns in text
                    if cta_text == "No CTA":
                        cta_pattern = r"(Shop Now|Learn More|اشتري الآن|تسوق الآن|احجز الآن|Order Now|Book Now|Send Message|Send message|تواصل معنا|مراسلة)"
                        cta_match = re.search(cta_pattern, whole_text, re.IGNORECASE)
                        if cta_match:
                            cta_text = cta_match.group(1)

                    # === 7. Advertiser Info (Transparency) ===
                    advertiser_info = {
                        "followers": "Unknown",
                        "category": "Unknown",
                        "created": "Unknown",
                        "location": "Unknown"
                    }
                    
                    try:
                        # Find transparency section (English or Arabic)
                        transparency_markers = ["About the advertiser", "Page transparency", "حول المعلن", "شفافية الصفحة"]
                        info_text = ""
                        
                        for marker in transparency_markers:
                            if marker.lower() in whole_text.lower():
                                # Split regardless of case
                                parts = re.split(re.escape(marker), whole_text, flags=re.IGNORECASE)
                                if len(parts) > 1:
                                    info_text = parts[1]
                                    break
                        
                        if info_text:
                            # Extract Followers
                            followers_match = re.search(r'([\d.,KMB]+\s+followers|[\d.,KMB]+\s+متابع)', info_text, re.IGNORECASE)
                            if followers_match:
                                advertiser_info["followers"] = followers_match.group(1).strip()
                            
                            # Extract Category
                            # Look for known categories
                            for line in info_text.split('\n')[:15]: # Check first 15 lines of section
                                line = line.strip()
                                # Common FB categories
                                if line and any(cat in line.lower() for cat in [
                                    "advertising", "shopping", "clothing", "business", "product", "service", 
                                    "real estate", "beauty", "health", "grocery", "mall", "consulting",
                                    "تسوّق", "ملابس", "نشاط تجاري", "منتج", "خدمة", "عقارات", "جمال", "صحة"
                                ]):
                                    advertiser_info["category"] = line
                                    break
                            
                            # Extract Page Creation
                            created_match = re.search(r'(Page created|تاريخ إنشاء الصفحة)\s+([A-Za-z]+\s+\d{1,2},\s+\d{4}|\d+\s+[\u0600-\u06FF]+\s+\d{4})', info_text, re.IGNORECASE)
                            if created_match:
                                advertiser_info["created"] = created_match.group(2).strip()
                            
                            # Extract Location
                            location_match = re.search(r'(Primary country|البلد الأساسي).*?:\s*(.*?)(?:\n|$)', info_text, re.IGNORECASE)
                            if location_match:
                                advertiser_info["location"] = location_match.group(2).strip()

                    except Exception as e:
                        print(f"Transparency Error: {e}")
                        pass
                    
                    # === 8. Status ===
                    ad_status = "Active"
                    if "Inactive" in whole_text or "غير نشط" in whole_text:
                        ad_status = "Inactive"
                    
                    # === 9. Launch Date & Duration ===
                    launch_date = "Unknown"
                    duration_days = "0"
                    date_match = re.search(r"(Started running on|بدأ تشغيل)[^\n]*?(\w{3}\s+\d+,?\s+\d{4}|\d+\s+\w+\s+\d{4})", whole_text)
                    if date_match:
                        launch_date = date_match.group(2)
                        # Calculate duration
                        try:
                            # Try parsing formats like "Feb 20, 2024" or "20 Feb 2024"
                            try:
                                start_dt = datetime.strptime(launch_date.replace(",", ""), "%b %d %Y")
                            except Exception:
                                start_dt = datetime.strptime(launch_date, "%d %b %Y")
                                
                            delta = datetime.now() - start_dt
                            duration_days = str(delta.days)
                        except Exception:
                            pass
                            
                    # === 9. Platforms (Advanced Detection) ===
                    platforms_found = set()
                    
                    # Strategy 1: Search whole block for aria-label (Best)
                    all_platforms = ["Facebook", "Instagram", "Messenger", "Audience Network", "WhatsApp", "Threads"]
                    for el in block.find_all(attrs={"aria-label": True}):
                        label = el["aria-label"]
                        for p in all_platforms:
                            if p in label:
                                platforms_found.add(p)
                    
                    # Strategy 2: CSS mask-position/background-position detection (Sprite Icons)
                    sprite_mapping = {
                        "-13px -863px": "Facebook", "-13px -850px": "Facebook", "-26px -863px": "Facebook", "0px -863px": "Facebook",
                        "-75px -270px": "Instagram", "-75px -296px": "Instagram", "0px -881px": "Instagram", "-13px -825px": "Instagram",
                        "-75px -283px": "Messenger", "-75px -309px": "Messenger",
                        "-115px -34px": "Audience Network", "-115px -47px": "Audience Network", "-115px -21px": "Audience Network", "-115px -56px": "Audience Network",
                        "0px -838px": "WhatsApp", # Common WhatsApp sprite
                    }
                    
                    # Search all tags with style (including background-position)
                    styled_els = block.find_all(True, style=lambda s: s and any(k in s for k in ["mask-position", "background-position"]))
                    for el in styled_els:
                        style = el.get("style", "")
                        for pos, platform in sprite_mapping.items():
                            if pos in style:
                                platforms_found.add(platform)
                    
                    # Strategy 3: Deep Container Scan (Search for platform names in text labels)
                    # Look for elements containing "Platform" or labels near icons
                    for container in block.find_all(["div", "span"]):
                        c_text = container.get_text(" ", strip=True)
                        for p in all_platforms:
                            if p in c_text:
                                platforms_found.add(p)
                    
                    # Strategy 4: Fallback to whole_text scan if still missing platforms
                    if len(platforms_found) < 3: # If we suspect we missed multi-platforms
                        for p in ["Instagram", "Messenger", "Audience Network", "WhatsApp", "Threads"]:
                            if p.lower() in whole_text.lower():
                                platforms_found.add(p)
                                
                    # Special check for Audience Network which often appears in small text or aria-labels
                    if "Audience Network" not in platforms_found:
                        if "Audience" in whole_text or any("Audience" in str(el.get("aria-label", "")) for el in block.find_all(attrs={"aria-label": True})):
                            platforms_found.add("Audience Network")

                    # Combine and deduplicate
                    unique_platforms = sorted(list(platforms_found))
                    platforms_str = ", ".join(unique_platforms) if unique_platforms else "Facebook"
                    
                    # === 10. Page URL ===
                    page_url = "Unavailable"
                    page_links = block.find_all("a", href=True)
                    for link in page_links:
                        href = link.get("href", "")
                        if "facebook.com" in href and "ads/library" not in href and "/posts/" not in href:
                            page_url = href
                            break
                    
                    # === 11. Reactions ===
                    reactions = "0"
                    react_match = re.search(r"(\d+(?:\.\d+)?[KM]?)\s*(likes?|reactions?|تفاعل)", whole_text, re.IGNORECASE)
                    if react_match:
                        reactions = react_match.group(1)
                    
                    # === 12. Impressions ===
                    impressions = "N/A"
                    imp_patterns = [
                        r"Impressions:?\s*(<\d+[KM]?|\d+[KM]?-\d+[KM]?|\d+[KM]?\+?)",
                        r"(Low impression count)",
                        r"(<\d+\s+impressions?)"
                    ]
                    for pattern in imp_patterns:
                        imp_match = re.search(pattern, whole_text, re.IGNORECASE)
                        if imp_match:
                            impressions = imp_match.group(1).strip()
                            break
                    
                    # === Build Ad Object ===
                    ad = {
                        "page": page_name,
                        "page_url": page_url,
                        "link": f"https://www.facebook.com/ads/library/?id={ad_id}",
                        "headline": ad_headline,
                        "creative": creative_text,
                        "media": img_url,
                        "reactions": reactions,
                        "status": ad_status,
                        "launch_date": launch_date,
                        "duration": duration_days,
                        "ad_id": ad_id,
                        "platforms": platforms_str,
                        "cta": cta_text,
                        "impressions": impressions,
                        # New Transparency Fields
                        "followers": advertiser_info["followers"],
                        "category": advertiser_info["category"],
                        "created": advertiser_info["created"],
                        "location": advertiser_info["location"],
                        "ad_variations": ad_variations
                    }
                    
                    ads.append(ad)
                    scraper_state["results"] = ads
                    scraper_state["current"] = len(ads)
                    
                except Exception:
                    continue
        
        scraper_state["message"] = f"Complete! Found {len(ads)} ads."
        scraper_state["current"] = len(ads)
        
        # Save to CSV
        if ads:
            filename = f"FB_ADS_{keyword}_{country}_{len(ads)}_ads.csv"
            try:
                with open(filename, "w", encoding="utf-8-sig", newline="") as f:
                    fieldnames = ["page", "page_url", "link", "headline", "creative", "media",
                                  "reactions", "status", "launch_date", "duration", "ad_id", 
                                  "platforms", "cta", "impressions", "ad_variations",
                                  "followers", "category", "created", "location"]
                    w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
                    w.writeheader()
                    w.writerows(ads)
            except Exception:
                pass
                
    except (InvalidSessionIdException, WebDriverException) as e:
        scraper_state["error"] = "BROWSER_DISCONNECTED"
        scraper_state["message"] = "⚠️ Browser disconnected: The search window was closed."
        print(f"Main Scraper Disconnect: {e}")
    except Exception as e:
        scraper_state["error"] = str(e)
        scraper_state["message"] = f"Error: {str(e)}"
    finally:
        scraper_state["running"] = False
        if driver:
            try:
                driver.quit()
            except:
                pass


# === Deep Transparency Fetch ===
def fetch_transparency_data(ad_id):
    """
    Opens individual ad page and clicks 'About' and 'Ads' tabs to get full data.
    Returns dict with followers, category, created, location, total_ads, etc.
    """
    result = {
        "followers": "Unknown",
        "category": "Unknown", 
        "created": "Unknown",
        "location": "Unknown",
        "page_name": "Unknown",
        "page_id": "Unknown",
        "username": "Unknown",
        "total_ads": "Unknown",
        "active_ads": "Unknown",
        "launch_date": "Unknown",
        "duration": "0",
        "video_path": None,
        "merged_count": "0",
        "name_changes": "0",
        "platforms": None,
        "success": False,
        "error": None
    }
    
    driver = None
    try:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import InvalidSessionIdException, WebDriverException
        
        try:
            driver = setup_driver()
        except Exception as e:
            result["error"] = f"Browser Error: {str(e)}"
            return result
        
        # Load cookies for login
        driver.get("https://www.facebook.com")
        time.sleep(2)
        load_cookies(driver, COOKIE_FILE)
        driver.refresh()
        time.sleep(2)
        
        # Go to ad page
        ad_url = f"https://www.facebook.com/ads/library/?id={ad_id}"
        driver.get(ad_url)
        time.sleep(5)
        
        # === Dismiss any modal that appears ===
        try:
            from selenium.webdriver.common.keys import Keys
            from selenium.webdriver.common.action_chains import ActionChains
            
            # Strategy 1: Try pressing ESC multiple times
            for _ in range(3):
                ActionChains(driver).send_keys(Keys.ESCAPE).perform()
                time.sleep(0.5)
            
            # Strategy 2: Try clicking the modal backdrop/overlay
            backdrop_selectors = [
                "//div[@data-visualcompletion='ignore']",
                "//div[contains(@class, 'x1n2onr6')]",
                "//div[@role='dialog']/parent::div",
            ]
            for selector in backdrop_selectors:
                try:
                    backdrops = driver.find_elements(By.XPATH, selector)
                    if backdrops:
                        # Click outside the modal content
                        driver.execute_script("arguments[0].click();", backdrops[0])
                        time.sleep(0.5)
                        break
                except Exception:
                    pass
            
            # Strategy 3: Try clicking close/back buttons
            close_selectors = [
                "//div[@aria-label='Close']",
                "//div[@aria-label='إغلاق']",
                "//div[@aria-label='Back']",
                "//div[@aria-label='رجوع']",
                "//*[contains(@class, 'x1i10hfl')][contains(@aria-label, 'Close')]"
            ]
            for selector in close_selectors:
                try:
                    close_btns = driver.find_elements(By.XPATH, selector)
                    if close_btns:
                        driver.execute_script("arguments[0].click();", close_btns[0])
                        time.sleep(0.5)
                        break
                except Exception:
                    pass
            
            # Strategy 4: Click in top-left corner to dismiss
            ActionChains(driver).move_by_offset(50, 50).click().perform()
            time.sleep(1)
            
        except Exception as e:
            print(f"Modal dismiss attempt: {e}")
        
        # Wait for header content to load
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//*[contains(text(), 'ID:') or contains(text(), 'Library ID') or contains(text(), 'Started running')]"))
            )
        except Exception:
            pass
            
        # Get content from the main page load (Header Data)
        soup = BeautifulSoup(driver.page_source, "html.parser")
        whole_text = soup.get_text("\n", strip=True)
        
        # Extract Library ID
        id_match = re.search(r"(?:Library ID|ID)[:\s·]+(\d+)", whole_text, re.IGNORECASE)
        if id_match:
            result["ad_id"] = id_match.group(1)
            
        # Extract Launch Date
        date_match = re.search(r"(?:Started running on|بدأ التشغيل في)[:\s·]+([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d+\s+\w+\s+\d{4})", whole_text, re.IGNORECASE)
        if date_match:
            result["launch_date"] = date_match.group(1).strip()
            
        # Extract Duration / Active time (Precise)
        # Use a more aggressive match to capture varied unit names (hrs, min, days, etc.)
        # Handle cases with dots, spaces, or colons as separators
        duration_patterns = [
            r"(?:Total active time|إجمالي وقت النشاط)[:\s·]+(.+?)(?:\s*\n|Platforms|المنصات|$)",
            r"(?:Started running on|بدأ التشغيل في).*?·\s*(?:Total active time|إجمالي وقت النشاط)?\s*(.+?)(?:\n|Platforms|المنصات|$)"
        ]
        for pattern in duration_patterns:
            duration_match = re.search(pattern, whole_text, re.IGNORECASE)
            if duration_match:
                dur_raw = duration_match.group(1).strip()
                # Clean up any trailing noise
                for noise in ["Platforms", "المنصات", "·", "|"]:
                    dur_raw = dur_raw.split(noise)[0].strip()
                if dur_raw and len(dur_raw) < 25:
                    result["duration"] = dur_raw
                    break
            
        # Initial Platform Check from Header
        platforms_set = set()
        for p in ["Facebook", "Instagram", "Messenger", "Audience Network", "WhatsApp", "Threads"]:
            if p.lower() in whole_text.lower():
                platforms_set.add(p)
        
        # === Click "About" Tab ===
        try:
            about_btn = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//div[@role='link' and contains(text(), 'About')]"))
            )
            # Use JavaScript click to bypass modal overlay
            driver.execute_script("arguments[0].scrollIntoView(true);", about_btn)
            time.sleep(0.5)
            driver.execute_script("arguments[0].click();", about_btn)
            time.sleep(3)
            
            # Parse About content
            soup = BeautifulSoup(driver.page_source, "html.parser")
            about_text = soup.get_text("\n", strip=True)
            
            # Extract Platforms from About section
            platforms_set = set()
            for p in ["Facebook", "Instagram", "Messenger", "Audience Network", "WhatsApp", "Threads"]:
                if p.lower() in about_text.lower():
                    platforms_set.add(p)
            
            # Also check icons via aria-label on this page
            for el in soup.find_all(attrs={"aria-label": True}):
                label = el["aria-label"]
                for p in ["Facebook", "Instagram", "Messenger", "Audience Network", "WhatsApp", "Threads"]:
                    if p.lower() in label.lower():
                        platforms_set.add(p)
            
            # Additional platform text check if header missed it
            for line in about_text.split('\n'):
                line = line.strip()
                for p in ["Facebook", "Instagram", "Messenger", "Audience Network", "WhatsApp", "Threads"]:
                    if p.lower() in line.lower() and len(line) < 30: # Likely a tag/label
                        platforms_set.add(p)
            
            if platforms_set:
                result["platforms"] = ", ".join(sorted(list(platforms_set)))
            
            # Extract Page ID
            page_id_match = re.search(r'ID:\s*(\d+)', about_text)
            if page_id_match:
                result["page_id"] = page_id_match.group(1)
            
            # Extract Usernames and Followers (Multi-account Support)
            # We look for Page Stats pattern: @handle followed by its follower count
            # or standalone follower counts.
            
            # Find all handles (@username)
            all_handles = re.findall(r'@([a-zA-Z0-9_\.]+)', about_text)
            
            # Find all follower counts
            all_stats = re.findall(r'([\d.,]+[KMB]?\s+(?:followers|متابع))', about_text, re.IGNORECASE)
            
            # Map them contextually if possible
            # Logic: If we see @handle followed quickly by N followers, they belong together.
            # For simplicity, we'll store them in a combined list or string.
            if all_stats:
                main_followers = all_stats[0].strip()
                result["followers"] = main_followers
                
                # If there are more stats and handles, try to link them
                linked_info = []
                for i, stat in enumerate(all_stats):
                    stat_val = stat.strip()
                    # Try to find a handle that appears before this stat in the text
                    # (This is a heuristic, but usually accurate in FB UI)
                    if i < len(all_handles):
                        linked_info.append(f"@{all_handles[i]} ({stat_val})")
                    elif i > 0: # Extra stats without handles (like the main page)
                        linked_info.append(stat_val)
                
                if linked_info:
                    # If we have @handles, use the first handle as the main username
                    if all_handles:
                        result["username"] = "@" + all_handles[0]
                    
                    # Overwrite followers with combined info if multiple
                    if len(all_stats) > 1:
                        result["followers"] = ", ".join(linked_info)
            elif all_handles:
                result["username"] = "@" + all_handles[0]
            
            # Extract Name Changes
            names_match = re.search(r'(Page name changed|تم تغيير اسم الصفحة)\s+(\d+)\s+(times?|مرة)', about_text, re.IGNORECASE)
            if names_match:
                result["name_changes"] = names_match.group(2)
            
            # Extract Followers
            followers_match = re.search(r'([\d.,]+[KMB]?\s+(followers|متابع))', about_text, re.IGNORECASE)
            if followers_match:
                result["followers"] = followers_match.group(1).strip()
            
            # Extract Category
            categories = ["Advertising", "Shopping", "Clothing", "Business", "Product", "Service", 
                          "Real Estate", "Beauty", "Health", "Grocery", "Mall", "Consulting",
                          "E-commerce", "Restaurant", "Education", "Entertainment", "Finance",
                          "Shopping & retail", "E-Commerce Website", "Software"]
            for line in about_text.split('\n'):
                line = line.strip()
                if line and any(cat.lower() in line.lower() for cat in categories):
                    if len(line) < 50:
                        result["category"] = line
                        break
            
            # Extract Page Created
            created_match = re.search(r'(Page created|تاريخ إنشاء الصفحة)\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d+\s+\w+\s+\d{4})', about_text, re.IGNORECASE)
            if created_match:
                result["created"] = created_match.group(2).strip()
            
            # Extract Location
            location_match = re.search(r'Primary country.*?[:\-]\s*(.*?)(?:\n|$)', about_text, re.IGNORECASE)
            if location_match:
                result["location"] = location_match.group(1).strip()
                
        except Exception as e:
            print(f"About tab error: {e}")
        
        # === Click "Ads" Tab ===
        try:
            ads_btn = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.XPATH, "//div[@role='link' and contains(text(), 'Ads')]"))
            )
            # Use JavaScript click to bypass modal overlay
            driver.execute_script("arguments[0].scrollIntoView(true);", ads_btn)
            time.sleep(0.5)
            driver.execute_script("arguments[0].click();", ads_btn)
            time.sleep(2)
            
            # Dismiss modal if appears on Ads tab
            try:
                ActionChains(driver).send_keys(Keys.ESCAPE).perform()
                time.sleep(1)
            except Exception:
                pass
            
            # Parse Ads content
            soup = BeautifulSoup(driver.page_source, "html.parser")
            ads_text = soup.get_text("\n", strip=True)
            
            # Extract total ads count - try multiple patterns
            total_patterns = [
                r'([\d,]+)\s+(?:total\s+)?(?:ads?|إعلان)',
                r'showing\s+([\d,]+)\s+(?:ads?|إعلان)',
                r'Ads\s*\(([\d,]+)\)',
                r'([\d,]+)\s+results?'
            ]
            for pattern in total_patterns:
                total_match = re.search(pattern, ads_text, re.IGNORECASE)
                if total_match:
                    result["total_ads"] = total_match.group(1).replace(',', '')
                    break
            
            # Count ad cards/items on the page as fallback
            if result["total_ads"] == "Unknown":
                ad_cards = soup.find_all('div', {'data-visualcompletion': 'ignore-dynamic'})
                if len(ad_cards) > 0:
                    result["total_ads"] = str(len(ad_cards))
            
            # Search for Active Ad Summary Text (Most Accurate)
            # Patterns like "1 active ad", "9 active ads", "1 results"
            active_summary_patterns = [
                r'([\d,]+)\s+active\s+ad',
                r'([\d,]+)\s+results',
                r'إجمالي النتائج:?\s*([\d,]+)',
                r'([\d,]+)\s+إعلانات?\s+نشطة'
            ]
            
            found_active_summary = False
            for pattern in active_summary_patterns:
                match = re.search(pattern, ads_text, re.IGNORECASE)
                if match:
                    result["active_ads"] = match.group(1).replace(',', '')
                    found_active_summary = True
                    break
            
            # Fallback: Count active badges only if no summary was found
            if not found_active_summary:
                active_badges = []
                for s in soup.find_all(string=True):
                    txt = s.strip()
                    if txt in ["Active", "نشط", "نشطة"]:
                        # Verify parent isn't a long text block or script
                        if s.parent and s.parent.name not in ['script', 'style', 'title']:
                            # Only count if it's not in the footer/sidebar (heuristic: check if inside a small wrapper)
                            if len(s.parent.get_text()) < 20: 
                                active_badges.append(s)
                
                if len(active_badges) > 0:
                    result["active_ads"] = str(len(active_badges))
                elif result.get("total_ads") != "Unknown" and int(result.get("total_ads", "0")) > 0:
                    result["active_ads"] = "1"
                
        except Exception as e:
            print(f"Ads tab error: {e}")
        
        # === Extract and Download Video ===
        try:
            import requests
            
            # Go back to ad page
            driver.get(ad_url)
            time.sleep(3)
            
            # Try to click on video play button
            play_btn_selectors = [
                "//i[contains(@class, 'x15mokao')]",
                "//div[contains(@class, 'x1n2onr6')]//i",
                "//*[contains(@style, 'background-image')][@class]",
                "//video",
            ]
            
            video_url = None
            for selector in play_btn_selectors:
                try:
                    play_btns = driver.find_elements(By.XPATH, selector)
                    if play_btns:
                        driver.execute_script("arguments[0].click();", play_btns[0])
                        time.sleep(2)
                        break
                except Exception:
                    pass
            
            # Extract video URL from page source
            soup = BeautifulSoup(driver.page_source, "html.parser")
            
            # Look for video elements
            video_elements = soup.find_all('video')
            for video in video_elements:
                src = video.get('src')
                if src and 'fbcdn' in src:
                    video_url = src
                    break
                source = video.find('source')
                if source:
                    src = source.get('src')
                    if src and 'fbcdn' in src:
                        video_url = src
                        break
            
            # Also search in page text for video URLs
            if not video_url:
                page_source = driver.page_source
                video_patterns = [
                    r'(https://video[^"\']+\.mp4[^"\']*)',
                    r'(https://[^"\']*fbcdn[^"\']*\.mp4[^"\']*)',
                ]
                for pattern in video_patterns:
                    match = re.search(pattern, page_source)
                    if match:
                        video_url = match.group(1)
                        break
            
            if video_url:
                result["video_url"] = video_url
                
                # Download video
                try:
                    video_filename = f"video_{ad_id}.mp4"
                    video_path = os.path.join("static", "videos", video_filename)
                    
                    # Ensure directory exists
                    os.makedirs(os.path.dirname(video_path), exist_ok=True)
                    
                    headers = {
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                        'Referer': 'https://www.facebook.com/'
                    }
                    response = requests.get(video_url, headers=headers, stream=True, timeout=30)
                    
                    if response.status_code == 200:
                        with open(video_path, 'wb') as f:
                            for chunk in response.iter_content(chunk_size=8192):
                                f.write(chunk)
                        result["video_path"] = f"/static/videos/{video_filename}"
                        print(f"Video downloaded: {video_path}")
                    else:
                        print(f"Video download failed: {response.status_code}")
                except Exception as e:
                    print(f"Video download error: {e}")
                    
        except Exception as e:
            print(f"Video extraction error: {e}")
        
        result["success"] = True
        
    except (InvalidSessionIdException, WebDriverException) as e:
        result["error"] = "Browser disconnected: The browser window was closed or crashed."
        print(f"Selenium Disconnect: {e}")
    except Exception as e:
        result["error"] = str(e)
        print(f"Transparency Data Error: {e}")
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
    
    return result

# === Flask Routes ===
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/ad/<ad_id>')
def ad_details(ad_id):
    """Render ad details page for a specific ad."""
    # Find the ad in results (memory)
    ad = None
    for result in scraper_state.get("results", []):
        if str(result.get("ad_id")) == str(ad_id):
            ad = result
            break
    
    # Fallback to CSV if not found in memory
    if not ad:
        # Find all CSV files starting with FB_ADS_
        csv_files = [f for f in os.listdir('.') if f.startswith('FB_ADS_') and f.endswith('.csv')]
        if csv_files:
            # Sort by modification time (newest first)
            csv_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
            
            for csv_file in csv_files:
                try:
                    with open(csv_file, 'r', encoding='utf-8-sig') as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            if str(row.get('ad_id')) == str(ad_id):
                                # Map CSV columns to memory structure
                                ad = {
                                    'ad_id': row.get('ad_id'),
                                    'page_name': row.get('page'),
                                    'page_url': row.get('page_url'),
                                    'headline': row.get('headline'),
                                    'creative_text': row.get('creative'),
                                    'media_url': row.get('media'),
                                    'status': row.get('status'),
                                    'launch_date': row.get('launch_date'),
                                    'duration_days': row.get('duration'),
                                    'platforms': row.get('platforms'),
                                    'cta': row.get('cta'),
                                    'impressions': row.get('impressions')
                                }
                                break
                except Exception:
                    continue
                if ad: break
    
    if not ad:
        return render_template('index.html')  # Fallback to main page
    
    # Normalize ad data for template (Handle both memory/CSV key styles)
    ad_data = {
        'ad_id': ad.get('ad_id', ''),
        'page_name': ad.get('page_name') or ad.get('page') or 'Unknown',
        'status': ad.get('status', 'Unknown'),
        'creative_text': ad.get('creative_text') or ad.get('creative') or 'No Text',
        'headline': ad.get('headline') or 'No Headline',
        'cta': ad.get('cta') or 'No CTA',
        'launch_date': ad.get('launch_date', 'Unknown'),
        'duration': ad.get('duration_days') or ad.get('duration') or '0',
        'platforms': ad.get('platforms') or 'Facebook',
        'impressions': ad.get('impressions') or 'N/A',
        'media_url': ad.get('media_url') or ad.get('media') or '',
        'page_url': ad.get('page_url') or 'N/A',
        # New Transparency Fields
        'followers': ad.get('followers') or 'Unknown',
        'category': ad.get('category') or 'Unknown',
        'created': ad.get('created') or 'Unknown',
        'location': ad.get('location') or 'Unknown',
        'page_id': ad.get('page_id') or 'Unknown',
        'username': ad.get('username') or 'Unknown',
        'total_ads': ad.get('total_ads') or 'Unknown',
        'active_ads': ad.get('active_ads') or 'Unknown',
        'video_path': ad.get('video_path'),
        'merged_count': ad.get('merged_count') or '0',
        'name_changes': ad.get('name_changes') or '0',
        'has_transparency': ad.get('has_transparency', False)
    }
    
    return render_template('ad_details.html', ad=ad_data)

@app.route('/api/ad/<ad_id>')
def get_ad_json(ad_id):
    """Return ad details as JSON."""
    for result in scraper_state.get("results", []):
        if result.get("ad_id") == ad_id:
            return jsonify(result)
    return jsonify({"error": "Ad not found"}), 404


@app.route('/api/ad/<ad_id>/transparency')
def get_ad_transparency(ad_id):
    """
    Deep fetch transparency data for a specific ad.
    Opens ad page, clicks About, extracts data.
    """
    result = fetch_transparency_data(ad_id)
    
    # Update the ad in memory if successful
    if result.get("success"):
        for ad in scraper_state.get("results", []):
            if ad.get("ad_id") == ad_id:
                ad["followers"] = result["followers"]
                ad["category"] = result["category"]
                ad["created"] = result["created"]
                ad["location"] = result["location"]
                ad["page_id"] = result.get("page_id", "Unknown")
                ad["username"] = result.get("username", "Unknown")
                ad["total_ads"] = result.get("total_ads", "Unknown")
                ad["active_ads"] = result.get("active_ads", "Unknown")
                ad["video_path"] = result.get("video_path")
                ad["merged_count"] = result.get("merged_count", "0")
                ad["name_changes"] = result.get("name_changes", "0")
                
                # Update Header Data if found
                if result.get("launch_date") and result["launch_date"] != "Unknown":
                    ad["launch_date"] = result["launch_date"]
                if result.get("duration") and result["duration"] != "0":
                    ad["duration_days"] = result["duration"]
                if result.get("platforms"):
                    ad["platforms"] = result.get("platforms")
                
                ad["has_transparency"] = True
                break
    
    return jsonify(result)


@app.route('/api/scrape', methods=['POST'])
def start_scrape():
    global scraper_state
    
    if scraper_state["running"]:
        return jsonify({"error": "Scraper already running"}), 400
    
    data = request.json
    keyword = data.get('keyword', '')
    country = data.get('country', 'EG')
    limit = data.get('limit', 20)
    
    if not keyword:
        return jsonify({"error": "Keyword required"}), 400
    
    # Start scraper in background thread
    thread = threading.Thread(target=run_scraper, args=(keyword, country, int(limit)))
    thread.daemon = True
    thread.start()
    
    return jsonify({"status": "started"})

@app.route('/api/status')
def get_status():
    return jsonify({
        "running": scraper_state["running"],
        "current": scraper_state["current"],
        "total": scraper_state["total"],
        "message": scraper_state["message"],
        "error": scraper_state["error"]
    })

@app.route('/api/results')
def get_results():
    global scraper_state
    
    # If memory is empty, try to load from latest CSV
    if not scraper_state["results"]:
        csv_files = [f for f in os.listdir('.') if f.startswith('FB_ADS_') and f.endswith('.csv')]
        if csv_files:
            # Sort by modification time (newest first)
            csv_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
            latest_csv = csv_files[0]
            
            loaded_ads = []
            try:
                with open(latest_csv, 'r', encoding='utf-8-sig') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        # Map CSV columns to memory structure
                        ad = {
                            'page': row.get('page') or row.get('page_name') or 'Unknown',
                            'page_url': row.get('page_url') or 'N/A',
                            'link': row.get('link') or '#',
                            'headline': row.get('headline') or 'No Headline',
                            'creative': row.get('creative') or row.get('creative_text') or 'No Text',
                            'media': row.get('media') or row.get('media_url') or '',
                            'status': row.get('status') or 'Unknown',
                            'launch_date': row.get('launch_date') or 'Unknown',
                            'duration': row.get('duration') or row.get('duration_days') or '0',
                            'ad_id': row.get('ad_id') or '',
                            'platforms': row.get('platforms') or 'Facebook',
                            'cta': row.get('cta') or 'No CTA',
                            'impressions': row.get('impressions') or 'N/A',
                            # New Transparency Fields (Load from CSV if available)
                            'followers': row.get('followers') or 'Unknown',
                            'category': row.get('category') or 'Unknown',
                            'created': row.get('created') or 'Unknown',
                            'location': row.get('location') or 'Unknown',
                            'is_high_performer': False 
                        }
                        
                        # Recalculate high performer flag
                        try:
                            duration = int(ad['duration'])
                            if duration >= 7:
                                ad['is_high_performer'] = True
                        except Exception:
                            pass
                            
                        loaded_ads.append(ad)
                
                if loaded_ads:
                    scraper_state["results"] = loaded_ads
                    scraper_state["current"] = len(loaded_ads)
                    scraper_state["total"] = len(loaded_ads)
                    scraper_state["message"] = f"Loaded {len(loaded_ads)} ads from cache"
                else:
                    print("Warning: CSV file read but found no valid ads.")
                    
            except Exception as e:
                print(f"Error loading CSV: {e}")
                # Print traceback for debugging
                import traceback
                traceback.print_exc()
                
    return jsonify(scraper_state["results"])

if __name__ == '__main__':
    print("\n" + "="*50)
    print("🚀 FB Ad Scraper GUI - Starting...")
    print("="*50)
    print("\nOpen your browser to: http://localhost:5000\n")
    app.run(host='0.0.0.0', port=5000, debug=False)

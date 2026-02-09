# FB_AdRipper_2025_Professional_Edition
# Compatible with Chrome versions 120 through 144+
import undetected_chromedriver as uc
from bs4 import BeautifulSoup
import time
import random
import csv
import os
import requests
import json
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from datetime import datetime

# --- Configuration & Constants ---
COOKIE_FILE = "facebook_cookies.json"
CREATIVES_DIR = "creatives"
DEFAULT_COUNTRY = "EG"
DEFAULT_ADS_COUNT = 20
MAX_SCROLL_ATTEMPTS = 200

def setup_driver():
    """Initializes and returns an undetected_chromedriver instance."""
    options = uc.ChromeOptions()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-extensions")
    options.add_argument("--no-first-run")
    options.add_argument("--no-service-autorun")
    options.add_argument("--password-store=basic")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--lang=en")  # Set browser language to English

    # Initialize driver (supports version matching)
    driver = uc.Chrome(options=options, use_subprocess=True, version_main=144)
    return driver

def save_cookies(driver, path):
    """Saves the current session cookies to a file."""
    try:
        with open(path, "w") as f:
            json.dump(driver.get_cookies(), f)
        print("[+] Cookies saved successfully.")
    except Exception as e:
        print(f"[!] Error saving cookies: {e}")

def load_cookies(driver, path):
    """Loads session cookies from a file if it exists."""
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                cookies = json.load(f)
                for cookie in cookies:
                    try:
                        driver.add_cookie(cookie)
                    except Exception:
                        # Some cookies might fail if domains don't match, just skip
                        pass
            print("[+] Cookies loaded successfully.")
            return True
        except Exception as e:
            print(f"[!] Error loading cookies: {e}")
            return False
    return False

def is_logged_in(driver):
    """Checks if the user is logged in by looking for account-specific elements."""
    try:
        WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div[aria-label*='Account'], div[aria-label*='حساب']"))
        )
        return True
    except:
        return False

def parse_relative_date(date_str):
    """Parses relative or absolute date strings into a standardized format."""
    # This is a rigorous implementation handling multiple formats
    date_str = date_str.replace("Started running on ", "").replace("بدأ تشغيل الإعلان في ", "")
    
    # Arabic Months Map
    months_ar = {
        'يناير': 1, 'فبراير': 2, 'مارس': 3, 'أبريل': 4, 'مايو': 5, 'يونيو': 6,
        'يوليو': 7, 'أغسطس': 8, 'سبتمبر': 9, 'أكتوبر': 10, 'نوفمبر': 11, 'ديسمبر': 12
    }
    
    current_date = datetime.now()
    d_obj = None

    try:
        # Try Arabic format (e.g., 5 فبراير 2024)
        for ar_month, num in months_ar.items():
            if ar_month in date_str:
                parts = date_str.split() 
                if len(parts) >= 3:
                    day = int(parts[0])
                    year = int(parts[2])
                    d_obj = datetime(year, num, day)
                    break
        
        # Try English format (e.g., Feb 5, 2024 or 5 Feb 2024)
        if not d_obj:
            for fmt in ["%b %d, %Y", "%d %b %Y", "%Y-%m-%d"]:
                try:
                    d_obj = datetime.strptime(date_str, fmt)
                    break
                except ValueError:
                    continue
                    
        if d_obj:
            duration = (current_date - d_obj).days
            return date_str, str(duration)
            
    except Exception:
        pass
        
    return date_str, "0"

def main():
    # --- User Input ---
    print("\n--- Facebook Ad Scraper Pro ---")
    keyword = input("Enter search keyword: ").strip()
    if not keyword:
        print("[!] Keyword is required.")
        return

    try:
        max_ads_count = int(input(f"Target number of ads (Default {DEFAULT_ADS_COUNT}): ") or DEFAULT_ADS_COUNT)
    except ValueError:
        max_ads_count = DEFAULT_ADS_COUNT

    country = input("Target Country Code (EG, US, SA, etc.): ").strip().upper() or DEFAULT_COUNTRY

    # --- Setup ---
    driver = setup_driver()
    time.sleep(3)
    
    # Ensure creatives directory exists
    os.makedirs(CREATIVES_DIR, exist_ok=True)
    
    print("...Initializing Facebook Session...")
    
    # --- Login / Session Management ---
    driver.get("https://www.facebook.com")
    time.sleep(3)

    if not load_cookies(driver, COOKIE_FILE):
        print("[!] No session cookies found. Please log in manually in the browser window.")
        input("[?] Press Enter after you have successfully logged in...")
        save_cookies(driver, COOKIE_FILE)
    else:
        driver.refresh()
        time.sleep(5)
        if not is_logged_in(driver):
            print("[!] Session expired. Please log in again manually.")
            input("[?] Press Enter after you have successfully logged in...")
            save_cookies(driver, COOKIE_FILE)
            
    print("[+] Login verified.")

    # --- Ad Library Access ---
    # Constructing the search URL
    search_url = (
        f"https://www.facebook.com/ads/library/"
        f"?active_status=all&ad_type=all&country={country}"
        f"&q={keyword.replace(' ', '%20')}"
        f"&sort_data[direction]=desc&sort_data[mode]=relevancy_monthly_grouped"
        f"&search_type=keyword_unordered&media_type=all"
    )

    try:
        print(f"--- Accessing Ad Library for: {keyword} ---")
        driver.get(search_url)
        # Random sleep to mimic human behavior
        time.sleep(random.uniform(8, 12))

        ads = []
        seen_ads = set()
        scroll_attempts = 0

        # --- Scraping Loop ---
        while len(ads) < max_ads_count and scroll_attempts < MAX_SCROLL_ATTEMPTS:
            scroll_attempts += 1
            print(f"--- Scroll #{scroll_attempts} | Collected: {len(ads)}/{max_ads_count} ads ---")

            # Scroll down
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(7) 

            soup = BeautifulSoup(driver.page_source, "html.parser")
            
            # Find ad blocks using dynamic class fallback or role
            blocks = soup.find_all(
                "div",
                class_=lambda x: x and any(c in x for c in ["xh8yej3", "x1n2onr6", "x1lliihq"]),
            )
            if not blocks:
                blocks = soup.find_all("div", role="article")

            for block in blocks:
                try:
                    # 1. Page Name extraction
                    name_tag = (
                        block.find("a", class_=lambda x: x and "xt0psk2" in x) 
                        or block.find("a", {"aria-label": True})
                        or block.find("span", class_=lambda x: x and "x1lliihq" in x and "x6jp38u" in x)
                    )
                    page_name = name_tag.get_text(strip=True) if name_tag else "Unknown Page"

                    # 2. Filtering noise
                    if any(noise in page_name for noise in ["Log In", "Library Report", "Facebook", "Meta", "تسجيل الدخول"]):
                        continue
                    
                    # --- QUALITY FILTER V1 ---
                    # If we couldn't even find the page name, it's likely a layout container, not an ad.
                    if page_name == "Unknown Page" or page_name == "غير معروف":
                        continue

                    # 3. Creative Text extraction
                    creative = (
                        block.find("div", class_=lambda x: x and "_7jyr" in x) 
                        or block.find("div", {"dir": "auto"})
                        or block.find("span", class_=lambda x: x and "x193iq5w" in x)
                    )
                    creative_text = creative.get_text(strip=True)[:500] if creative else "No Text"

                    # 4. Ad Link extraction
                    link_tag = block.find("a", href=lambda x: x and "/ads/library" in x)
                    ad_link = (
                        "https://www.facebook.com" + link_tag["href"].split("&")[0]
                        if link_tag else ""
                    )

                    # --- Deduplication Logic (Enhanced v3) ---
                    # 1. Try to find ID strictly (Digits Only)
                    ad_id = "Unknown"
                    import re
                    
                    # Search for strict ID pattern
                    id_match = re.search(r"ID:\s*(\d+)", block.get_text())
                    if id_match:
                        ad_id = id_match.group(1)
                    else:
                        id_span = block.find("span", string=lambda x: x and "ID:" in x)
                        if id_span:
                            nums = re.findall(r"\d+", id_span.get_text())
                            if nums: ad_id = nums[0]

                    # --- QUALITY FILTER V2 ---
                    if ad_id == "Unknown":
                        continue

                    # 4. Ad Link Construction (Deterministic)
                    # Instead of scraping unstable <a> tags, we build it logicall using the ID
                    ad_link = f"https://www.facebook.com/ads/library/?id={ad_id}"

                    # 5. Image / Media extraction
                    img = block.find("img")
                    img_url = img["src"] if img and "http" in img.get("src", "") else ""
                    
                    # Generate Unique Key (Now strictly based on ID)
                    unique_key = ad_id
                    
                    if unique_key in seen_ads:
                        continue
                    seen_ads.add(unique_key)
                    
                    # 6. Status Extraction
                    status_tag = block.find("span", string=lambda x: x and any(s in x for s in ["Active", "Inactive", "نشط", "غير نشط"]))
                    ad_status = status_tag.get_text(strip=True) if status_tag else "Active"

                    # 7. Date & Duration Extraction
                    launch_date = "Unknown"
                    duration_days = "0"
                    
                    whole_text = block.get_text('\n') # Use newline sep to separate footer lines
                    
                    date_match = re.search(r"(Started running on|Launched on|بدأ تشغيل الإعلان في)\s+(.+?)(?=\n|$)", whole_text)
                    if date_match:
                        launch_date_raw = date_match.group(2).strip()
                        launch_date, duration_days = parse_relative_date(launch_date_raw)

                    # 8. Platforms Extraction
                    platforms_found = []
                    for p in ["Facebook", "Instagram", "Messenger", "Audience Network"]:
                        # Check labels or icons
                        if block.find("div", {"aria-label": p}) or p in whole_text:
                            platforms_found.append(p)
                    platforms_str = ", ".join(set(platforms_found)) if platforms_found else "Facebook"

                    # 9. CTA
                    cta_tag = block.find("div", role="button")
                    cta_text = cta_tag.get_text(strip=True) if cta_tag else "No Button"

                    # 10. Headline
                    # Strategy: Valid headlines are often bold text in the footer, distinct from CTA
                    ad_headline = "No Headline"
                    if cta_tag:
                        footer = cta_tag.find_parent("div").find_parent("div")
                        # Get all bold spans
                        bolds = footer.find_all("span", style=lambda x: x and "bold" in x)
                        for b in bolds:
                            txt = b.get_text(strip=True)
                            if txt and txt != cta_text and len(txt) > 3 and "ID:" not in txt:
                                ad_headline = txt
                                break

                    # 11. Page URL
                    page_link_tag = block.find("a", href=lambda x: x and "facebook.com" in x and "ads/library" not in x)
                    page_url = page_link_tag["href"] if page_link_tag else "Unavailable"

                    # 12. Reactions 
                    # Regex for "1.5K likes" or similar patterns only
                    reactions = "0"
                    react_match = re.search(r"(\d+(?:\.\d+)?[KM]?)\s*(likes|reactions|تفاعل|Like)", whole_text, re.IGNORECASE)
                    if react_match:
                        reactions = react_match.group(1)

                    # 13. Impressions (New)
                    # Look for specific keywords like "Impressions: <100" or "Low impression count"
                    impressions = "N/A"
                    imp_match = re.search(r"(Impressions:?\s*<[^<\n]+|Low impression count)", whole_text, re.IGNORECASE)
                    if imp_match:
                        impressions = imp_match.group(1).strip()

                    # Populate Ad Object
                    ads.append({
                        "Page": page_name,
                        "Page URL": page_url,
                        "Link": ad_link,
                        "Headline": ad_headline,
                        "Creative": creative_text,
                        "Media": img_url,
                        "Reactions": reactions,
                        "Status": ad_status,
                        "Launch Date": launch_date,
                        "Duration": duration_days,
                        "Ad ID": ad_id,
                        "Platforms": platforms_str,
                        "CTA": cta_text,
                        "Impressions": impressions
                    })
                    
                    print(f"[+] Extracted: {page_name} | ID: {ad_id} | Impressions: {impressions}")

                    # 12. Download Creative Image
                    if img_url:
                        try:
                            # Optimized download
                            SafeName = "".join(x for x in page_name if x.isalnum())[:15]
                            ext = "jpg"
                            if "png" in img_url: ext = "png"
                            fname = f"{CREATIVES_DIR}/{SafeName}_{ad_id}.{ext}"
                            if not os.path.exists(fname): # Don't redownload
                                r = requests.get(img_url, timeout=5)
                                with open(fname, "wb") as f:
                                    f.write(r.content)
                        except:
                            pass

                    # Check Limit
                    if len(ads) >= max_ads_count:
                        print(f"\n[!] Limit reached ({max_ads_count} ads). Stopping extraction.")
                        break

                except Exception:
                    # Generic scraping error, continue to next block
                    continue
            
            # Check Outer Loop Break
            if len(ads) >= max_ads_count:
                break

    except Exception as e:
        print(f"[!] Critical Error: {e}")

    # --- Save Results ---
    if ads:
        filename = f"FB_ADS_{keyword}_{country}_{len(ads)}_ads.csv"
        try:
            with open(filename, "w", encoding="utf-8-sig", newline="") as f:
                fieldnames = ["Page", "Page URL", "Link", "Headline", "Creative", "Media", 
                            "Reactions", "Status", "Launch Date", "Duration", "Ad ID", "Platforms", "CTA", "Impressions"]
                w = csv.DictWriter(f, fieldnames=fieldnames)
                w.writeheader()
                w.writerows(ads)
            print(f"\n[SUCCESS] Successfully scraped {len(ads)} unique ads.")
            print(f"[FILE] Saved to: {filename}")
        except Exception as e:
             print(f"[!] Error saving CSV: {e}")
    else:
        print("[-] No ads found. Try broadening your keywords.")

    # Cleanup (Suppress WinError 6)
    import sys
    
    try:
        # Suppress stderr to hide the benign WinError 6 from undetected_chromedriver
        devnull = open(os.devnull, 'w')
        old_stderr = sys.stderr
        sys.stderr = devnull
        
        try:
            driver.quit()
        except:
            pass
            
        sys.stderr = old_stderr
        devnull.close()
    except:
        pass

    print("--- Scraping Completed ---")

if __name__ == "__main__":
    main()

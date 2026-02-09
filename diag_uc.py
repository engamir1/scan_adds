import undetected_chromedriver as uc

try:
    print("Testing uc.Chrome with version_main=144...")
    options = uc.ChromeOptions()
    options.add_argument("--headless") # Headless for fast test
    driver = uc.Chrome(options=options, version_main=144)
    driver.get("https://www.google.com")
    print(f"Success! Page title: {driver.title}")
    driver.quit()
except Exception as e:
    print(f"Failed with version_main=144: {e}")
    try:
        print("Testing uc.Chrome without version_main...")
        driver = uc.Chrome(options=options)
        driver.get("https://www.google.com")
        print(f"Success! Page title: {driver.title}")
        driver.quit()
    except Exception as e2:
        print(f"Failed without version_main: {e2}")

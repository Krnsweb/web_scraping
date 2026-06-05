import os
import json
import time
import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
import gspread
from gspread_dataframe import set_with_dataframe

print("🚀 Starting Automated Scraper & Updater...")

# ── 1. Authenticate with Google Sheets ────────────────────────────
print("\n🔑 Authenticating with Google Service Account...")
creds_json = os.environ.get('GOOGLE_CREDENTIALS')

if not creds_json:
    raise ValueError("❌ GOOGLE_CREDENTIALS environment variable is missing!")

credentials_dict = json.loads(creds_json)
gc = gspread.service_account_from_dict(credentials_dict)
print("  ✅ Authentication successful!")

# ── 2. Launch Chrome (Configured for GitHub Actions) ──────────────
print("\n🌐 Launching Headless Chrome...")
options = Options()
options.add_argument("--headless=new")
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")
options.add_argument("--window-size=1920,1080")

# Selenium 4 will automatically find the Chrome installed by GitHub Actions
driver = webdriver.Chrome(options=options)
WEBSITE_URL = "https://mlaladsup.in"

try:
    print(f"  Loading {WEBSITE_URL}...")
    driver.get(WEBSITE_URL)

    # Wait for page to load
    WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.ID, "yearId")))
    print("  ✅ Page loaded.")

    # Select '2025-26'
    print("\n⏳ Selecting year 2025-26...")
    year_dropdown = Select(driver.find_element(By.ID, "yearId"))
    year_dropdown.select_by_visible_text("2025-26")
    
    # Wait for AJAX Data
    time.sleep(8) 
    try:
        WebDriverWait(driver, 15).until(EC.invisibility_of_element_located((By.CLASS_NAME, "dataTables_processing")))
        WebDriverWait(driver, 45).until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "table.dataTable tbody tr")) > 0)
        print("  ✅ Data rows detected.")
    except Exception:
        print("  ⚠️ Wait timed out. Attempting extraction anyway...")

    # Expand table to 'All'
    try:
        entries_dropdown = Select(driver.find_element(By.CSS_SELECTOR, "select[name$='_length']"))
        entries_dropdown.select_by_visible_text("All")
        time.sleep(5)
        print("  ✅ Selected 'All' entries.")
    except Exception:
        print("  ℹ️ Relying on pagination.")

    # ── 3. Extract Data ───────────────────────────────────────────────
    print("\n🕵️‍♂️ Scraping data...")
    all_data = []
    page_num = 1

    while True:
        rows = driver.find_elements(By.CSS_SELECTOR, "table.dataTable tbody tr")
        page_row_count = 0
        
        for row in rows:
            row_text = row.text.strip()
            if "No data" in row_text or "Loading" in row_text:
                continue
                
            cols = row.find_elements(By.TAG_NAME, "td")
            col_data = [col.get_attribute("innerText").strip() for col in cols]
            
            if col_data:
                all_data.append(col_data)
                page_row_count += 1

        if page_row_count == 0 and page_num == 1:
            print("  ⚠️ Table empty for 2025-26.")
            break

        try:
            next_btn = driver.find_element(By.CSS_SELECTOR, ".paginate_button.next:not(.disabled), .page-item.next:not(.disabled) a")
            driver.execute_script("arguments[0].click();", next_btn)
            time.sleep(3)
            page_num += 1
        except Exception:
            print(f"  ✅ Scraping finished at page {page_num}. Total rows: {len(all_data)}")
            break

finally:
    driver.quit()
    print("✅ Chrome closed.")

# ── 4. Process and Upload Data ────────────────────────────────────
if not all_data:
    print("❌ No data collected. Exiting.")
else:
    print("\n🧹 Formatting Data...")
    df = pd.DataFrame(all_data)
    df.drop_duplicates(inplace=True)
    
    # Keep only the first 12 columns in case extra hidden columns were grabbed
    df = df.iloc[:, :12]
    
    # Hardcode headers
    df.columns = [
        "क्रम संo", "माननीय विधायक का नाम व क्षेत्र", "वित्तीय वर्ष", "नोडल जनपद", 
        "गत वित्तीय वर्ष की अवशेष धनराशि (लाख में)", "आवंटित धनराशि (लाख में)", 
        "योग (अवशेष + आवंटित) (लाख में)", "स्वीकृत धनराशि (लाख में)", 
        "स्वीकृति हेतु अवशेष धनराशि (लाख में)", "व्यय धनराशि (लाख में)", 
        "अवशेष धनराशि (लाख में)", "प्रतिबद्ध धनराशि (लाख में)"
    ]
    df = df.fillna("")
    print("  ✅ Headers applied.")

    # Upload to Google Sheets
    SHEET_NAME = "MLALADS_Scraping"
    print(f"\n📈 Pushing to Google Sheet: '{SHEET_NAME}'...")
    
    try:
        spreadsheet = gc.open(SHEET_NAME)
        worksheet = spreadsheet.sheet1 
        worksheet.clear()
        set_with_dataframe(worksheet, df, include_column_header=True)
        print(f"🎉 SUCCESS! {len(df)} rows successfully pushed to Google Sheets.")
    except Exception as e:
        print(f"❌ Error uploading to Google Sheets: {e}")

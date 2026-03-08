import requests
import time
import os
import shutil
import random
import re
import uuid
from datetime import datetime
from colorama import init, Fore, Back
from concurrent.futures import ThreadPoolExecutor, as_completed
import math

# Inisialisasi colorama
init(autoreset=True)

def tampilkan_ascii():
    ascii_art = r"""
   ▄████████  ▄█   ▄█          ▄████████ ███▄▄▄▄       ███                  ██   ██      ██   ██     
  ███    ███ ███  ███         ███    ███ ███▀▀▀██▄ ▀█████████▄                ███          ███       
  ███    █▀  ███▌ ███         ███    █▀  ███   ███    ▀███▀▀██                ███          ███       
  ███        ███▌ ███        ▄███▄▄▄     ███   ███     ███   ▀              ██   ██      ██   ██     
▀███████████ ███▌ ███       ▀▀███▀▀▀     ███   ███     ███             ██                          ██
         ███ ███  ███         ███    █▄  ███   ███     ███              ███                      ███ 
   ▄█    ███ ███  ███▌    ▄   ███    ███ ███   ███     ███               █ █████ ████  ████ █████ █  
 ▄████████▀  █▀   █████▄▄██   ██████████  ▀█   █▀     ▄████▀              ██ ██ ██ ██████ ██ ██ ██   
                  ▀                                                         ███████ ████ ███████         
    """
    print(Fore.GREEN + Back.BLACK + ascii_art)
    print(Fore.GREEN + "Mulai proses dorking...\n")

# TULIS API KEY ANDA DI SINI
GOOGLE_API_KEYS = [

]

CX_IDS = [
    "14bbb3f2faa164513"
]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36",
]

current_key_index = 0
current_cx_index = 0

found_domains = set()
found_domains_normalized = set()

RUN_ID = None
RUN_CACHE_DIR = None

RESULT_FILENAME = "Result_Dork. txt"

LOAD_CACHE_TODAY = True
LOAD_CACHE_ALL_DATES = True

# ========== BARU:  Config untuk auto-detect halaman terakhir ==========
AUTO_MODE = False
MAX_AUTO_PAGES = 100  # Safety limit (max 100 halaman = 1000 hasil)
STOP_ON_EMPTY_RESULTS = 3  # Berhenti jika 3 halaman berturut-turut kosong
# =====================================================================

def get_cache_folder():
    """Return path to date-based cache folder (no run-specific). Ensure it exists."""
    today = datetime.now().strftime("%Y-%m-%d")
    cache_folder = os.path.join("cache", today)
    if not os.path.exists(cache_folder):
        os.makedirs(cache_folder, exist_ok=True)
    return cache_folder

def get_cache_root():
    """Return root cache folder where per-date folders live (e.g., ./cache)."""
    return "cache"

def create_run_cache():
    """
    Create a run-specific cache directory inside cache/YYYY-MM-DD/run_<run_id>. 
    Sets RUN_ID and RUN_CACHE_DIR globals.
    """
    global RUN_ID, RUN_CACHE_DIR
    cache_folder = get_cache_folder()
    timestamp = datetime.now().strftime("%H%M%S")
    rand = uuid.uuid4().hex[:6]
    RUN_ID = f"{timestamp}_{rand}"
    RUN_CACHE_DIR = os.path.join(cache_folder, f"run_{RUN_ID}")
    os.makedirs(RUN_CACHE_DIR, exist_ok=True)
    return RUN_ID, RUN_CACHE_DIR

def normalize_domain(domain, strip_www=True):
    """
    Normalize a host-like string to a canonical hostname while PRESERVING subdomains.
    """
    if not domain:
        return ""

    d = domain.strip().lower()

    if "://" in d:
        try:
            d = d.split("://", 1)[1]
        except Exception:
            pass

    if "/" in d:
        d = d.split("/", 1)[0]

    if "@" in d:
        try:
            d = d.split("@", 1)[1]
        except Exception:
            pass

    if ":" in d: 
        if d.startswith("[") and "]" in d:
            if not d.endswith("]"):
                parts = d.rsplit(":", 1)
                if len(parts) == 2 and parts[1].isdigit():
                    d = parts[0]
        else:
            parts = d.rsplit(":", 1)
            if len(parts) == 2 and parts[1].isdigit():
                d = parts[0]

    d = d.rstrip(".")

    if strip_www and d.startswith("www."):
        d = d[4:]

    if not d:
        return ""

    return d

def load_domain_history(filename="domain_history.txt"):
    """
    Load domain history and normalize all entries (store normalized hostnames).
    """
    domains = set()
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    nd = normalize_domain(line)
                    if nd:
                        domains.add(nd)
        except Exception: 
            pass

    return domains

def load_all_cache(all_dates=True):
    """
    Read all . txt files under cache root (recursively) and return a set of normalized hostnames.
    """
    results = set()
    base = get_cache_root() if all_dates else get_cache_folder()

    if not os.path.exists(base):
        return results

    for root, _, files in os.walk(base):
        for fname in files:
            if not fname.lower().endswith(".txt"):
                continue
            path = os.path.join(root, fname)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        nd = normalize_domain(line)
                        if nd: 
                            results.add(nd)
            except Exception:
                continue
    return results

def append_domain_history(domains, filename="domain_history.txt"):
    """
    Append ONLY normalized domains to master history and to run-specific domain_history file.
    """
    if not domains:
        return

    global RUN_CACHE_DIR
    if RUN_CACHE_DIR is None:
        create_run_cache()

    existing = load_domain_history(filename)

    to_write = sorted(set(domains) - existing)
    if not to_write:
        return

    cache_path_run = os.path.join(RUN_CACHE_DIR, f"domain_history_{RUN_ID}. txt")
    with open(filename, "a", encoding="utf-8") as f_main, open(cache_path_run, "a", encoding="utf-8") as f_cache:
        for domain in to_write:
            f_main. write(domain + "\n")
            f_cache.write(domain + "\n")

def simpan_ke_file(filename, data_list):
    """
    Save data_list lines to both main file and run-specific cache file.
    """
    if not data_list:
        return

    global RUN_CACHE_DIR, RESULT_FILENAME
    if RUN_CACHE_DIR is None:
        create_run_cache()

    if filename == "Result_Dork.txt": 
        filename_main = RESULT_FILENAME
    else:
        filename_main = filename

    cache_path_run = os.path.join(RUN_CACHE_DIR, f"{os.path.basename(filename_main)}")
    with open(filename_main, "a", encoding="utf-8") as f_main, open(cache_path_run, "a", encoding="utf-8") as f_cache:
        for data in data_list:
            f_main.write(data + "\n")
            f_cache. write(data + "\n")

def backup_domain_history(filename="domain_history.txt"):
    cache_folder = get_cache_folder()
    now = datetime.now().strftime("%Y-%m-%d")
    backup_filename = os.path.join(cache_folder, f"domain_history_backup_{now}.txt")
    if os.path.exists(filename):
        shutil.copyfile(filename, backup_filename)
        print(f"{Fore.CYAN}[i] Backup domain history berhasil disimpan di: {backup_filename}")
    else:
        print(f"{Fore.YELLOW}[! ] Tidak ada {filename} untuk backup.")

def baca_dorks_dari_file(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def dapatkan_api_key():
    global current_key_index
    key = GOOGLE_API_KEYS[current_key_index]
    print(f"{Fore.BLUE}[#] Menggunakan API Key ke-{current_key_index+1}: {key}")
    return key

def ganti_api_key():
    global current_key_index
    current_key_index += 1
    if current_key_index >= len(GOOGLE_API_KEYS):
        print(Fore.RED + "[!] Semua API key sudah limit/banned.  Stop proses!")
        exit(1)
    print(Fore. YELLOW + f"[! ] Ganti ke API key ke-{current_key_index+1}: {GOOGLE_API_KEYS[current_key_index]}")

def dapatkan_cx_id():
    global current_cx_index
    cx = CX_IDS[current_cx_index]
    current_cx_index = (current_cx_index + 1) % len(CX_IDS)
    return cx

def extract_domains_from_json(json_data):
    """
    Extract host portion from search item links. 
    """
    domains = set()
    try:
        for item in json_data. get("items", []):
            link = item.get("link", "")
            if link:
                try:
                    if "://" in link:
                        host = link.split("://", 1)[1].split("/", 1)[0]
                    else:
                        host = link.split("/", 1)[0]
                    if host:
                        domains.add(host)
                except Exception:
                    continue
    except Exception:
        pass
    return domains

# ========== BARU: Fungsi untuk get total results dari API response ==========
def get_total_results_from_json(json_data):
    """
    Extract total results dari Google Custom Search API response.
    Returns:  (total_results_int, has_more_pages_bool)
    """
    try:
        search_info = json_data.get("searchInformation", {})
        total_str = search_info.get("totalResults", "0")
        total = int(total_str)
        
        # Check apakah ada next page
        queries = json_data.get("queries", {})
        has_next = "nextPage" in queries
        
        return total, has_next
    except Exception: 
        return 0, False

def hitung_max_halaman(total_results):
    """
    Hitung maksimal halaman yang bisa di-fetch berdasarkan total results.
    Google CSE limit: maksimal 100 hasil bisa diambil (10 halaman).
    """
    if total_results == 0:
        return 0
    # Setiap halaman = 10 hasil
    max_pages_possible = math.ceil(total_results / 10)
    # Google CSE limit: max 100 results (10 pages)
    return min(max_pages_possible, 10)
# =============================================================================

# ========== UPDATED: Function cari_satu_halaman ==========
def cari_satu_halaman(dork, start, retries=3):
    """
    UPDATED: Return (result_text, domains_set, total_results, has_more_pages)
    """
    for attempt in range(1, retries + 1):
        api_key = dapatkan_api_key()
        cx_id = dapatkan_cx_id()
        params = {
            "key": api_key,
            "cx":  cx_id,
            "q": dork,
            "start": start,
            "num":  10
        }
        headers = {
            "User-Agent": random.choice(USER_AGENTS)
        }
        try:
            print(f"{Fore.MAGENTA}[! ] Request Google Custom Search:  Dork='{dork}' Halaman={((start-1)//10)+1} APIKEY={api_key[: 10]}...")
            res = requests.get("https://www.googleapis.com/customsearch/v1", params=params, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                domains = extract_domains_from_json(data)
                total_results, has_more = get_total_results_from_json(data)
                
                if not domains:
                    print(f"{Fore.RED}[! ] '{dork}' Page {((start-1)//10)+1} - Tidak ada domain ditemukan")
                    return res.text, set(), total_results, has_more
                    
                return res.text, domains, total_results, has_more
            elif res.status_code in [403, 429]:
                print(f"{Fore.RED}[x] API key limit/banned (HTTP {res.status_code}) [APIKEY:  {api_key[:10]}...]")
                ganti_api_key()
                continue
            else:
                print(f"{Fore.RED}[! ] HTTP {res.status_code} error untuk dork '{dork}' [APIKEY: {api_key[:10]}...]")
                return None, set(), 0, False
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            print(f"{Fore.RED}[! ] Percobaan {attempt}/{retries} gagal koneksi:  {e} [APIKEY: {api_key[:10]}...]")
            time.sleep(2)
        except requests.exceptions.RequestException as e:
            print(f"{Fore.RED}[!] Error lain: {e} [APIKEY: {api_key[:10]}...]")
            return None, set(), 0, False
    print(f"{Fore.RED}[x] Gagal total dork '{dork}' page {((start-1)//10)+1} setelah {retries} percobaan")
    return None, set(), 0, False
# ==========================================================

def main():
    tampilkan_ascii()

    global found_domains, found_domains_normalized, RUN_ID, RUN_CACHE_DIR, RESULT_FILENAME, AUTO_MODE
    cache_folder = get_cache_folder()
    create_run_cache()

    if os.path.exists("domain_history.txt"):
        backup = input("Backup domain_history.txt sebelum mulai? (y/n): ").lower()
        if backup == "y":
            backup_domain_history()

    # Load master history
    found_domains = load_domain_history()

    # Optionally load and merge cache files
    if LOAD_CACHE_TODAY: 
        try:
            if LOAD_CACHE_ALL_DATES:
                print(f"{Fore.CYAN}[i] LOAD_CACHE_TODAY aktif: memuat semua file cache (semua tanggal) untuk menghindari duplikat lintas-run...")
            else:
                print(f"{Fore.CYAN}[i] LOAD_CACHE_TODAY aktif: memuat file cache hanya untuk tanggal hari ini...")
            cache_domains = load_all_cache(all_dates=LOAD_CACHE_ALL_DATES)
            added = cache_domains - found_domains
            if added:
                print(f"{Fore. CYAN}[i] Menambahkan {len(added)} domain dari cache ke history in-memory (akan di-skip saat dorking).")
            else:
                print(f"{Fore.CYAN}[i] Tidak ada domain baru dari cache.")
            found_domains.update(cache_domains)
        except Exception as e:
            print(f"{Fore. YELLOW}[!] Gagal memuat cache: {e}")

    found_domains_normalized = set(found_domains)

    while True:
        fname = input("Masukkan nama file dork (. txt): ").strip()
        if not os.path.exists(fname):
            print(Fore.RED + "File tidak ditemukan, coba lagi.\n")
            continue
        try:
            dorks = baca_dorks_dari_file(fname)
            if not dorks:
                print(Fore.RED + "File kosong, isi dork terlebih dahulu.\n")
                continue
            break
        except Exception as e: 
            print(Fore.RED + f"Gagal baca file: {e}\n")

    # Prompt user for custom result filename
    custom_result = input("Nama file hasil yang diinginkan (kosong = Result_Dork.txt): ").strip()
    if custom_result:
        if not os.path.splitext(custom_result)[1]:
            custom_result = custom_result + ".txt"
        RESULT_FILENAME = custom_result
    print(f"{Fore.CYAN}[i] Hasil akan disimpan ke: {RESULT_FILENAME}")

    # ========== BARU: Tanya mode dorking ==========
    print(f"\n{Fore.YELLOW}=== PILIH MODE DORKING ===")
    print(f"{Fore.CYAN}1. Mode Manual - Tentukan halaman awal dan akhir sendiri")
    print(f"{Fore.CYAN}2. Mode Auto - Dorking sampai halaman terakhir yang tersedia")
    
    mode_choice = input(f"{Fore.GREEN}Pilih mode (1/2): ").strip()
    
    if mode_choice == "2":
        AUTO_MODE = True
        start_page = int(input("Masukkan halaman mulai (default 1): ") or "1")
        end_page = MAX_AUTO_PAGES  # Set to safety limit
        print(f"{Fore.CYAN}[i] Mode AUTO aktif:  Dorking sampai halaman terakhir (max {MAX_AUTO_PAGES} halaman)")
        print(f"{Fore.CYAN}[i] Script akan berhenti otomatis jika tidak ada hasil lagi")
    else:
        AUTO_MODE = False
        start_page = int(input("Masukkan halaman mulai (misal 1): "))
        end_page = int(input("Masukkan halaman akhir (misal 10): "))
    # ==============================================

    total_new_domains = 0
    total_failed_dorks = 0

    for dork in dorks:
        print(f"\n{Fore. CYAN}{'='*60}")
        print(f"{Fore.CYAN}== Mulai dorking: {dork} ==")
        print(f"{Fore.CYAN}{'='*60}\n")
        
        sukses = False
        new_domains_all_pages = set()
        empty_page_counter = 0
        actual_end_page = end_page

        # ========== BARU: Logic untuk AUTO MODE ==========
        if AUTO_MODE:
            # Fetch first page to get total results
            print(f"{Fore.YELLOW}[AUTO] Mengambil halaman pertama untuk deteksi total hasil...")
            result, domains_raw, total_results, has_more = cari_satu_halaman(dork, (start_page - 1) * 10 + 1)
            
            if result and total_results > 0:
                max_pages = hitung_max_halaman(total_results)
                actual_end_page = min(start_page + max_pages - 1, MAX_AUTO_PAGES)
                print(f"{Fore.GREEN}[AUTO] Total hasil: {total_results} | Max halaman yang tersedia: {max_pages}")
                print(f"{Fore.GREEN}[AUTO] Akan dorking dari halaman {start_page} sampai {actual_end_page}")
                
                # Process first page results
                if domains_raw:
                    raw_to_norm = {}
                    for raw in domains_raw:
                        nd = normalize_domain(raw, strip_www=True)
                        if nd:
                            raw_to_norm. setdefault(nd, raw)
                    
                    domains_normalized = set(raw_to_norm.keys())
                    domains_filtered_normalized = domains_normalized - found_domains_normalized - new_domains_all_pages
                    
                    if domains_filtered_normalized:
                        domains_filtered_raw = [raw_to_norm[nd] for nd in domains_filtered_normalized]
                        new_domains_all_pages.update(domains_filtered_normalized)
                        print(f"{Fore.GREEN}[+] {dork} Page {start_page} | Domain baru: {len(domains_filtered_raw)}")
                        for raw in domains_filtered_raw: 
                            print(f"    {Fore.GREEN}- {raw}")
                        
                        urls = [f"https://{nd}/" for nd in sorted(domains_filtered_normalized)]
                        simpan_ke_file("Result_Dork.txt", urls)
                        sukses = True
                    else:
                        print(f"{Fore. YELLOW}[~] {dork} Page {start_page} | Semua domain sudah ada")
                
                # Continue with remaining pages SEQUENTIALLY (bukan parallel)
                for page in range(start_page + 1, actual_end_page + 1):
                    time.sleep(1)  # Rate limiting
                    result, domains_raw, _, has_more = cari_satu_halaman(dork, (page - 1) * 10 + 1)
                    
                    if not result:
                        print(f"{Fore.RED}[AUTO] Gagal fetch page {page}, lanjut ke halaman berikutnya...")
                        empty_page_counter += 1
                        if empty_page_counter >= STOP_ON_EMPTY_RESULTS:
                            print(f"{Fore. YELLOW}[AUTO] {STOP_ON_EMPTY_RESULTS} halaman berturut-turut gagal/kosong, stop dorking untuk '{dork}'")
                            break
                        continue
                    
                    if not domains_raw:
                        empty_page_counter += 1
                        print(f"{Fore.YELLOW}[AUTO] Page {page} kosong ({empty_page_counter}/{STOP_ON_EMPTY_RESULTS})")
                        if empty_page_counter >= STOP_ON_EMPTY_RESULTS:
                            print(f"{Fore.YELLOW}[AUTO] {STOP_ON_EMPTY_RESULTS} halaman berturut-turut kosong, stop dorking untuk '{dork}'")
                            break
                        continue
                    
                    # Reset counter jika dapat hasil
                    empty_page_counter = 0
                    
                    # Process domains
                    raw_to_norm = {}
                    for raw in domains_raw: 
                        nd = normalize_domain(raw, strip_www=True)
                        if nd: 
                            raw_to_norm. setdefault(nd, raw)
                    
                    domains_normalized = set(raw_to_norm.keys())
                    domains_filtered_normalized = domains_normalized - found_domains_normalized - new_domains_all_pages
                    
                    if domains_filtered_normalized:
                        domains_filtered_raw = [raw_to_norm[nd] for nd in domains_filtered_normalized]
                        new_domains_all_pages.update(domains_filtered_normalized)
                        print(f"{Fore.GREEN}[+] {dork} Page {page} | Domain baru: {len(domains_filtered_raw)}")
                        for raw in domains_filtered_raw:
                            print(f"    {Fore.GREEN}- {raw}")
                        
                        urls = [f"https://{nd}/" for nd in sorted(domains_filtered_normalized)]
                        simpan_ke_file("Result_Dork. txt", urls)
                        sukses = True
                    else: 
                        print(f"{Fore.YELLOW}[~] {dork} Page {page} | Semua domain sudah ada")
                    
                    # Check jika API bilang tidak ada halaman berikutnya
                    if not has_more:
                        print(f"{Fore.YELLOW}[AUTO] API menunjukkan tidak ada halaman berikutnya, stop di page {page}")
                        break
            else:
                print(f"{Fore.RED}[AUTO] Gagal fetch halaman pertama atau tidak ada hasil untuk '{dork}'")
                simpan_ke_file("Trash_Dork.txt", [dork])
                total_failed_dorks += 1
                continue
        
        # ========== ELSE:  MANUAL MODE (menggunakan ThreadPoolExecutor seperti sebelumnya) ==========
        else:
            max_threads = 8
            with ThreadPoolExecutor(max_workers=max_threads) as executor:
                futures = {
                    executor.submit(cari_satu_halaman, dork, (page - 1) * 10 + 1): page
                    for page in range(start_page, end_page + 1)
                }

                for future in as_completed(futures):
                    page = futures[future]
                    result, domains_raw, total_results, has_more = future.result()

                    if result: 
                        raw_to_norm = {}
                        for raw in domains_raw: 
                            nd = normalize_domain(raw, strip_www=True)
                            if nd: 
                                raw_to_norm. setdefault(nd, raw)
                        domains_normalized = set(raw_to_norm.keys())

                        domains_filtered_normalized = domains_normalized - found_domains_normalized - new_domains_all_pages

                        if not domains_filtered_normalized:
                            print(f"{Fore. YELLOW}[~] {dork} Page {page} | Semua domain sudah ada, dilewati.")
                            continue

                        domains_filtered_raw = [raw_to_norm[nd] for nd in domains_filtered_normalized]

                        new_domains_all_pages.update(domains_filtered_normalized)

                        if domains_filtered_raw:
                            print(f"{Fore.GREEN}[+] {dork} Page {page} | Domain baru:  {len(domains_filtered_raw)}")
                            for raw in domains_filtered_raw:
                                print(f"    {Fore.GREEN}- {raw}  (norm -> {normalize_domain(raw)})")

                        dup_norm = domains_normalized & (found_domains_normalized | new_domains_all_pages)
                        dup_raw = [raw_to_norm[nd] for nd in dup_norm if nd in raw_to_norm]
                        if dup_raw:
                            print(f"{Fore.RED}[!] {dork} Page {page} | Domain duplicate (skip): {len(dup_raw)}")
                            for d in dup_raw:
                                print(f"    {Fore.RED}- {d}  (norm -> {normalize_domain(d)})")

                        if domains_filtered_normalized:
                            urls = [f"https://{nd}/" for nd in sorted(domains_filtered_normalized)]
                            simpan_ke_file("Result_Dork.txt", urls)

                        sukses = True
                    else: 
                        print(f"{Fore.RED}[x] Gagal di halaman {page} untuk dork:  {dork}")
        # =========================================================================================

        if not sukses:
            simpan_ke_file("Trash_Dork.txt", [dork])
            total_failed_dorks += 1
            print(f"{Fore.RED}[x] Dork dimasukkan ke Trash_Dork.txt karena gagal semua halaman:  {dork}")
        else:
            append_domain_history(new_domains_all_pages)
            found_domains. update(new_domains_all_pages)
            found_domains_normalized.update(new_domains_all_pages)
            total_new_domains += len(new_domains_all_pages)
            print(f"{Fore. GREEN}[✓] Selesai dorking '{dork}' | Total domain baru: {len(new_domains_all_pages)}")

    print(f"\n{Fore.CYAN}=== Summary Run Dorking ===")
    print(f"{Fore.CYAN}Total domain baru ditemukan: {total_new_domains}")
    print(f"{Fore.CYAN}Total dork gagal: {total_failed_dorks}")
    print(f"{Fore.CYAN}Cache run disimpan di folder: {RUN_CACHE_DIR}")
    print(f"{Fore. CYAN}Master history file:  domain_history. txt")

if __name__ == "__main__": 
    main()
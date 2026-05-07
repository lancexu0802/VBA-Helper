import os
import zipfile
import requests
from bs4 import BeautifulSoup


HTML_FILE = "tbody.html"

DOWNLOAD_DIR = "downloads"
UNZIP_DIR = "unzipped"

TARGET_DATE = "20260501"

os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(UNZIP_DIR, exist_ok=True)


def get_zip_links_from_html():
    with open(HTML_FILE, "r", encoding="utf-8") as f:
        html = f.read()

    soup = BeautifulSoup(html, "html.parser")

    links = []

    for tr in soup.find_all("tr"):
        name_td = tr.find("td", class_="name")
        a = tr.find("a", href=True)

        if name_td is None or a is None:
            continue

        file_name = name_td.get_text(strip=True)

        if not file_name.startswith("SPPHLZNP6905_"):
            continue

        if not file_name.endswith("_csv"):
            continue

        parts = file_name.split("_")
        if len(parts) < 4:
            continue

        date_part = parts[1]

        if date_part != TARGET_DATE:
            continue

        url = a["href"]

        links.append({
            "file_name": file_name,
            "url": url
        })

    return links


def download_zip(file_name, url):
    zip_path = os.path.join(DOWNLOAD_DIR, file_name + ".zip")

    if os.path.exists(zip_path):
        print(f"Skip existing: {zip_path}")
        return zip_path

    print(f"Downloading: {file_name}")

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    r = requests.get(url, headers=headers, stream=True, timeout=60)

    if r.status_code != 200:
        print(f"Failed: {file_name}, status={r.status_code}")
        return None

    with open(zip_path, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)

    return zip_path


def unzip_file(zip_path):
    if zip_path is None:
        return

    print(f"Unzipping: {zip_path}")

    with zipfile.ZipFile(zip_path, "r") as z:
        z.extractall(UNZIP_DIR)


def main():
    links = get_zip_links_from_html()

    print(f"Found {len(links)} zip links")

    for item in links:
        zip_path = download_zip(item["file_name"], item["url"])
        unzip_file(zip_path)


if __name__ == "__main__":
    main()

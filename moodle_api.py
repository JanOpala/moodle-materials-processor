import os
import re
import requests
from urllib.parse import urlparse, unquote
from pathlib import Path

def get_token(login: str, password: str) -> str:
    """Zwraca token Moodle wygenerowany przez Twój backend (/auth/login)."""
    url = f"{BASE_API}/auth/login"
    r = requests.post(url, json={"username": login, "password": password}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    token = data.get("token")
    if not token:
        raise RuntimeError(f"Login failed / no token. Response: {data}")
    return token

def get_courses(token: str):
    """Zwraca listę kursów użytkownika (GET /courses)."""
    url = f"{BASE_API}/courses"
    r = requests.get(url, headers={"X-Moodle-Token": token}, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def get_course_contents(token: str, course_id: int, only=None, flat=False):
    params = {}
    if only: params["only"] = only
    if flat: params["flat"] = "true"
    r = requests.get(
        f"{BASE_API}/courses/{course_id}/contents",
        headers={"X-Moodle-Token": token},
        params=params,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()

def add_token(fileurl: str, token: str) -> str:
    """Dopnij ?token=... (albo &token=...) jeśli go nie ma."""
    if not fileurl:
        return fileurl
    if "token=" in fileurl:
        return fileurl
    sep = "&" if "?" in fileurl else "?"
    return f"{fileurl}{sep}token={token}"

def safe_name(name: str) -> str:
    """Windows-safe filename."""
    name = unquote(name or "").strip().replace("\n", " ").replace("\r", " ")
    name = re.sub(r'[<>:"/\\|?*]+', "_", name)
    return name or "file"

def get_course_files(token: str, course_id: int):
    """Zwraca spłaszczone tylko pliki z kursu."""
    url = f"{BASE_API}/courses/{course_id}/contents"
    r = requests.get(
        url,
        headers={"X-Moodle-Token": token},
        params={"flat": "true", "only": "files"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()

def download_course_files(token: str, course_id: int, dest_dir: str = "downloads",
                          use_proxy: bool = False):
    """
    Pobiera wszystkie pliki z kursu do folderu:
      downloads/course_<ID>/

    use_proxy=False  -> dopina ?token= do fileurl (to o co prosiłeś).
    use_proxy=True   -> leci przez /api/fileproxy (gdyby hosting blokował dopinanie tokenu).
    """
    files = get_course_files(token, course_id)
    course_dir = os.path.join(dest_dir, f"course_{course_id}")
    os.makedirs(course_dir, exist_ok=True)

    ok = skipped = failed = 0
    s = requests.Session()

    for i, f in enumerate(files, 1):
        fileurl = f.get("fileurl", "")
        filename = f.get("filename") or os.path.basename(urlparse(fileurl).path) or f"file_{i}"
        filename = safe_name(filename)
        target = os.path.join(course_dir, filename)

        # jeśli istnieje i rozmiar się zgadza – pomiń
        expected_size = f.get("filesize")
        if expected_size and os.path.exists(target) and os.path.getsize(target) == expected_size:
            skipped += 1
            print(f"[{i}/{len(files)}] SKIP  {filename} (już jest)")
            continue

        # wybór URL-a
        if use_proxy:
            # proxy dopina token po swojej stronie
            from requests.utils import requote_uri
            url = f"{BASE_API}/fileproxy?url={requote_uri(fileurl)}"
            headers = {"X-Moodle-Token": token}
        else:
            url = add_token(fileurl, token)
            headers = {}

        try:
            with s.get(url, headers=headers, timeout=TIMEOUT, stream=True) as r:
                r.raise_for_status()
                with open(target, "wb") as fh:
                    for chunk in r.iter_content(64 * 1024):
                        if chunk:
                            fh.write(chunk)
            ok += 1
            print(f"[{i}/{len(files)}] OK    {filename}")
        except Exception as e:
            failed += 1
            print(f"[{i}/{len(files)}] ERR   {filename}: {e}")

    print(f"\nDone: {ok} pobrano, {skipped} pominięto, {failed} błędów. -> {course_dir}")
    return {"downloaded": ok, "skipped": skipped, "failed": failed, "out_dir": course_dir}
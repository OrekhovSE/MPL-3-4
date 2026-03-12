from __future__ import annotations

from datetime import date, datetime
import hashlib
import logging
from pathlib import Path
import re
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from settings import (
    DATA_RAW_DIR,
    DownloaderSettings,
)


LOGGER = logging.getLogger(__name__)

OLE_MAGIC = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
ZIP_MAGIC = b"PK\x03\x04"


def _create_session(cfg: DownloaderSettings) -> requests.Session:
    session = requests.Session()
    retries = Retry(
        total=cfg.max_retries,
        connect=cfg.max_retries,
        read=cfg.max_retries,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update({"User-Agent": cfg.user_agent})
    return session


def _extract_daily_excel_links(html: str, page_url: str) -> list[tuple[str, date | None]]:
    soup = BeautifulSoup(html, "html.parser")
    links: list[tuple[str, date | None]] = []
    seen: set[str] = set()

    for anchor in soup.select("a[href]"):
        href = anchor.get("href", "").strip()
        if not href:
            continue

        lower_href = href.lower()
        if "oil_xls_" not in lower_href:
            continue

        absolute = urljoin(page_url, href)
        if absolute in seen:
            continue
        seen.add(absolute)

        trade_date = None
        match = re.search(r"oil_xls_(\d{14})", lower_href)
        if match:
            try:
                trade_date = datetime.strptime(match.group(1)[:8], "%Y%m%d").date()
            except ValueError:
                trade_date = None

        links.append((absolute, trade_date))

    return links


def _extract_total_pages(html: str) -> int:
    soup = BeautifulSoup(html, "html.parser")
    total_pages = 1
    for anchor in soup.select("a[href]"):
        href = anchor.get("href", "").strip()
        if not href:
            continue

        parsed = urlparse(href)
        query = parse_qs(parsed.query)
        for value in query.get("page", []):
            match = re.match(r"page-(\d+)", value.strip().lower())
            if match:
                total_pages = max(total_pages, int(match.group(1)))

    return total_pages


def _build_page_url(base_page_url: str, page_number: int) -> str:
    if page_number <= 1:
        return base_page_url
    separator = "&" if "?" in base_page_url else "?"
    return f"{base_page_url}{separator}page=page-{page_number}"


def _filename_from_url(url: str) -> str:
    raw_name = Path(urlparse(url).path).name
    if raw_name:
        return raw_name
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16] + ".xls"


def _filename_from_response(response: requests.Response, fallback_url: str) -> str:
    content_disposition = response.headers.get("Content-Disposition", "")
    match = re.search(r'filename\\*?=(?:UTF-8\\\'\\\')?\"?([^\";]+)\"?', content_disposition)
    if match:
        name = match.group(1).strip()
        if name:
            return name
    return _filename_from_url(fallback_url)


def _is_valid_excel_bytes(content: bytes) -> bool:
    if len(content) < 8:
        return False
    if content.startswith(OLE_MAGIC):
        return len(content) % 512 == 0
    if content.startswith(ZIP_MAGIC):
        return True
    return False


def download_new_excels(settings: DownloaderSettings | None = None) -> list[Path]:
    cfg = settings or DownloaderSettings()
    session = _create_session(cfg)
    DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)

    try:
        first_page_response = session.get(cfg.page_url, timeout=cfg.request_timeout_sec)
        first_page_response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Не удалось загрузить страницу {cfg.page_url}: {exc}") from exc

    total_pages = _extract_total_pages(first_page_response.text)
    pages_to_scan = max(1, min(cfg.max_pages_to_scan, total_pages))
    daily_links: list[tuple[str, date | None]] = []
    seen_links: set[str] = set()

    for page_number in range(1, pages_to_scan + 1):
        if page_number == 1:
            page_url = cfg.page_url
            page_html = first_page_response.text
        else:
            page_url = _build_page_url(cfg.page_url, page_number)
            try:
                page_response = session.get(page_url, timeout=cfg.request_timeout_sec)
                page_response.raise_for_status()
                page_html = page_response.text
            except requests.RequestException as exc:
                LOGGER.warning("Не удалось загрузить страницу %s: %s", page_url, exc)
                continue

        for url, trade_date in _extract_daily_excel_links(page_html, page_url):
            if url in seen_links:
                continue
            seen_links.add(url)
            daily_links.append((url, trade_date))

    LOGGER.info(
        "Найдено ежедневных Excel-ссылок: %s (проверено страниц: %s, всего страниц: %s)",
        len(daily_links),
        pages_to_scan,
        total_pages,
    )

    downloaded_paths: list[Path] = []
    existing_files = {path.name for path in DATA_RAW_DIR.glob("*") if path.is_file()}

    for url, trade_date in daily_links:
        if trade_date is not None:
            if trade_date > cfg.date_to:
                continue
            if cfg.date_from is not None and trade_date < cfg.date_from:
                continue

        try:
            file_response = session.get(url, timeout=cfg.request_timeout_sec)
            file_response.raise_for_status()
        except requests.RequestException as exc:
            LOGGER.warning("Не удалось скачать файл %s: %s", url, exc)
            continue

        if "pdf" in file_response.headers.get("Content-Type", "").lower():
            continue

        content = file_response.content
        if not _is_valid_excel_bytes(content):
            LOGGER.warning("Пропущен некорректный Excel-файл: %s", url)
            continue

        filename = _filename_from_response(file_response, url)
        if filename in existing_files:
            continue

        out_path = DATA_RAW_DIR / filename
        out_path.write_bytes(content)
        existing_files.add(filename)
        downloaded_paths.append(out_path)
        LOGGER.info("Скачан файл: %s", out_path.name)

    return downloaded_paths

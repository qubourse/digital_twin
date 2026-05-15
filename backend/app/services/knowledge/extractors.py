from __future__ import annotations

import base64
import io
import ipaddress
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx
import structlog
import trafilatura

logger = structlog.get_logger(__name__)

_CONVERSATION_LINE = re.compile(
    r"^(?P<role>"
    r"User|Utilisateur|Human|Humain|Assistant|AI|Bot|ChatGPT|"
    r"Vous|Moi|Me|System|Système"
    r")\s*[:：]\s*(?P<content>.*)$",
    re.IGNORECASE,
)

_TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".log", ".xml", ".html"}
_PDF_EXTENSIONS = {".pdf"}
_DOCX_EXTENSIONS = {".docx"}


def extract_plain_text(content: str) -> str:
    return content.strip()


def normalize_conversation(content: str) -> str:
    lines = content.replace("\r\n", "\n").split("\n")
    blocks: list[str] = []
    current_role: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_role, current_lines
        if current_role and current_lines:
            body = "\n".join(current_lines).strip()
            if body:
                blocks.append(f"[{current_role}]\n{body}")
        current_role = None
        current_lines = []

    for line in lines:
        match = _CONVERSATION_LINE.match(line.strip())
        if match:
            flush()
            current_role = match.group("role").strip()
            rest = match.group("content").strip()
            current_lines = [rest] if rest else []
        elif current_role is not None:
            current_lines.append(line)
        else:
            if line.strip():
                blocks.append(line)

    flush()
    if blocks:
        return "\n\n".join(blocks)
    return content.strip()


def extract_file_text(
    data: bytes,
    *,
    filename: str,
    mime_type: str | None,
) -> str:
    lower = filename.lower()
    if any(lower.endswith(ext) for ext in _TEXT_EXTENSIONS):
        return _decode_text_bytes(data)

    if any(lower.endswith(ext) for ext in _PDF_EXTENSIONS):
        return _extract_pdf(data)

    if any(lower.endswith(ext) for ext in _DOCX_EXTENSIONS):
        return _extract_docx(data)

    if mime_type:
        if mime_type.startswith("text/") or mime_type in (
            "application/json",
            "application/xml",
        ):
            return _decode_text_bytes(data)
        if mime_type == "application/pdf":
            return _extract_pdf(data)
        if mime_type in (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ):
            return _extract_docx(data)

    raise ValueError(
        f"Type de fichier non pris en charge : {filename or mime_type or 'inconnu'}. "
        "Formats acceptés : txt, md, csv, json, pdf, docx."
    )


def _decode_text_bytes(data: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    raise ValueError("Impossible de décoder le fichier texte (encodage non reconnu).")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            parts.append(text.strip())
    result = "\n\n".join(parts).strip()
    if not result:
        raise ValueError("Aucun texte extrait du PDF (document scanné ou vide).")
    return result


def _extract_docx(data: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    result = "\n\n".join(parts).strip()
    if not result:
        raise ValueError("Aucun texte extrait du document Word.")
    return result


def validate_public_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Seules les URL http et https sont acceptées.")
    if not parsed.netloc:
        raise ValueError("URL invalide.")
    host = parsed.hostname
    if not host:
        raise ValueError("URL invalide.")
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        raise ValueError("Les URL locales ne sont pas autorisées.")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return url.strip()
    if addr.is_private or addr.is_loopback or addr.is_link_local:
        raise ValueError("Les adresses privées ne sont pas autorisées.")
    return url.strip()


def _url_html_diagnostics(html: str) -> dict[str, Any]:
    """Indices rapides pour comprendre un échec d'extraction (SPA, page vide, etc.)."""
    lower = html.lower()
    title_match = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
    title = title_match.group(1).strip() if title_match else None
    meta_desc_match = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)',
        html,
        re.IGNORECASE,
    )
    meta_description = (
        meta_desc_match.group(1).strip() if meta_desc_match else None
    )
    visible = re.sub(r"<[^>]+>", " ", html)
    visible_text = " ".join(visible.split())
    has_app_shell = any(
        marker in lower
        for marker in ('id="app"', "id='app'", 'id="root"', "id='root'")
    )
    return {
        "html_title": title,
        "meta_description_chars": len(meta_description) if meta_description else 0,
        "script_tags": lower.count("<script"),
        "visible_text_chars": len(visible_text),
        "likely_spa": has_app_shell and len(visible_text) < 200,
    }


def _trafilatura_chars(text: str | None) -> int:
    return len(text.strip()) if text and text.strip() else 0


async def fetch_url_text(url: str, *, timeout: float = 30.0) -> tuple[str, str | None]:
    started = time.perf_counter()
    try:
        safe_url = validate_public_url(url)
    except ValueError as exc:
        logger.warning("url.validate_failed", url=url, reason=str(exc))
        raise

    logger.info("url.fetch_start", url=safe_url, timeout_s=timeout)

    headers = {
        "User-Agent": "DigitalTwin/0.1 (+https://github.com/digitaltwin)",
        "Accept": "text/html,application/xhtml+xml",
    }
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            max_redirects=5,
        ) as client:
            response = await client.get(safe_url, headers=headers)
            response.raise_for_status()
            html = response.text
            final_url = str(response.url)
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "url.fetch_http_error",
            url=safe_url,
            status_code=exc.response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        raise
    except httpx.RequestError as exc:
        logger.warning(
            "url.fetch_network_error",
            url=safe_url,
            error_type=type(exc).__name__,
            reason=str(exc) or type(exc).__name__,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        raise

    content_type = response.headers.get("content-type", "")
    redirected = final_url.rstrip("/") != safe_url.rstrip("/")
    fetch_ms = round((time.perf_counter() - started) * 1000)

    logger.info(
        "url.fetch_ok",
        url=safe_url,
        final_url=final_url,
        redirected=redirected,
        status_code=response.status_code,
        content_type=content_type.split(";")[0] if content_type else None,
        html_chars=len(html),
        duration_ms=fetch_ms,
    )

    extracted = trafilatura.extract(
        html,
        url=final_url,
        include_comments=False,
        include_tables=True,
        favor_precision=True,
    )
    precision_chars = _trafilatura_chars(extracted)
    logger.info(
        "url.extract_attempt",
        strategy="precision",
        url=safe_url,
        text_chars=precision_chars,
        success=precision_chars > 0,
    )
    if precision_chars > 0:
        logger.info(
            "url.extract_ok",
            url=safe_url,
            strategy="precision",
            text_chars=precision_chars,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        return extracted.strip(), final_url

    fallback = trafilatura.extract(
        html,
        url=final_url,
        include_comments=False,
        favor_recall=True,
    )
    recall_chars = _trafilatura_chars(fallback)
    logger.info(
        "url.extract_attempt",
        strategy="recall",
        url=safe_url,
        text_chars=recall_chars,
        success=recall_chars > 0,
    )
    if recall_chars > 0:
        logger.info(
            "url.extract_ok",
            url=safe_url,
            strategy="recall",
            text_chars=recall_chars,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        return fallback.strip(), final_url

    diagnostics = _url_html_diagnostics(html)
    logger.warning(
        "url.extract_failed",
        url=safe_url,
        final_url=final_url,
        html_chars=len(html),
        precision_chars=precision_chars,
        recall_chars=recall_chars,
        duration_ms=round((time.perf_counter() - started) * 1000),
        **diagnostics,
    )
    hint = (
        " Page probablement rendue en JavaScript (SPA) : le HTML téléchargé "
        "ne contient presque pas de texte visible."
        if diagnostics.get("likely_spa")
        else None
    )
    raise ValueError(
        "Impossible d'extraire le contenu de cette page. "
        "Essayez une autre URL ou collez le texte manuellement."
        + (hint or "")
    )


def image_to_data_url(data: bytes, mime_type: str) -> str:
    encoded = base64.standard_b64encode(data).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"

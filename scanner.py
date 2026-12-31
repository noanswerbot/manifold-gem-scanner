#!/usr/bin/env python3
"""
Pure-stdlib Manifold Markets 3x/day scanner (Paper-Trade First).

Default tournament-verified mode: Hydrogen Only (ENABLE_FLASH_ENSEMBLE="0")
  Stage 0  — Python pre-filter (0 API calls): new, low-trader, liquid BINARY + Google News RSS
  Stage 1  — gemini-3.5-flash-lite triage (~500 RPD): objectivity, clarity & RSS relevance gate
  Stage 2a — Blind gemini-4-hydrogen (15/day cap): NO Manifold prob shown
  Stage 2b — [Optional, ENABLE_FLASH_ENSEMBLE="1"] Blind gemini-3.8-flash (15/day cap)
  Stage 3  — Python edge & CPMM slippage gate (plus agreement gate when ensemble is enabled)
  Stage 4  — gemini-4-hydrogen Devil's-Advocate double-check (ONLY when Stage 3 triggers)

Zero external pip installs, zero CSVs, zero WebSockets, zero hardcoded secrets.

Run offline self-tests:
    python3 scanner.py --self-test
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Configuration (environment variables only; zero hardcoded secrets)
# ---------------------------------------------------------------------------

def _env_int(name: str, default: int, alt_name: str | None = None) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw and alt_name:
        raw = os.environ.get(alt_name, "").strip()
    return int(raw) if raw else default


def _env_float(name: str, default: float, alt_name: str | None = None) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw and alt_name:
        raw = os.environ.get(alt_name, "").strip()
    return float(raw) if raw else default


def load_config() -> dict[str, Any]:
    # Stay at Ṁ3.0 default (Ṁ5 jumps slippage from ~0.91pp -> ~1.50pp). Hard cap <= Ṁ5.0.
    raw_bet = _env_float("DEFAULT_BET_MANA", 3.0)
    capped_bet = round(min(max(raw_bet, 1.0), 5.0), 2)
    raw_w = _env_float("ENSEMBLE_HYDROGEN_WEIGHT", 0.60)
    w_h = min(max(raw_w, 0.0), 1.0)
    return {
        "gemini_api_key": os.environ.get("GEMINI_API_KEY", "").strip(),
        "triage_model": os.environ.get("TRIAGE_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        "hydrogen_model": os.environ.get("HYDROGEN_MODEL", "gemini-4-hydrogen").strip() or "gemini-4-hydrogen",
        "flash_model": os.environ.get("FLASH_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash",
        "enable_flash_ensemble": os.environ.get("ENABLE_FLASH_ENSEMBLE", "0").strip() == "1",
        "manifold_api_key": os.environ.get("MANIFOLD_API_KEY", "").strip(),
        # Safe default: any value other than exact "0" stays in paper-trade mode.
        "dry_run": os.environ.get("DRY_RUN", "1").strip() != "0",
        "manifold_api_base": os.environ.get("MANIFOLD_API_BASE", "https://api.manifold.markets/v0").rstrip("/"),
        "max_age_hours": _env_int("MAX_AGE_HOURS", 72, "LOOKBACK_HOURS"),
        "max_traders": _env_int("MAX_TRADERS", 5, "MAX_UNIQUE_BETTORS"),
        "min_liquidity": _env_float("MIN_LIQUIDITY", 100.0, "MIN_LIQUIDITY_MANA"),
        "min_edge": _env_float("MIN_EDGE", 0.12),
        "max_model_disagreement": _env_float("MAX_MODEL_DISAGREEMENT", 0.15),
        "ensemble_hydrogen_weight": w_h,
        "default_bet_mana": capped_bet,
        "max_triage_per_run": _env_int("MAX_TRIAGE_PER_RUN", 20),
        "max_hydrogen_calls_per_run": _env_int("MAX_HYDROGEN_CALLS_PER_RUN", 5),
        "max_hydrogen_calls_per_day": _env_int("MAX_HYDROGEN_CALLS_PER_DAY", 15),
        "max_flash_calls_per_run": _env_int("MAX_FLASH_CALLS_PER_RUN", 5),
        "max_flash_calls_per_day": _env_int("MAX_FLASH_CALLS_PER_DAY", 15),
        "max_rss_headlines": _env_int("MAX_RSS_HEADLINES", 6),
        "api_delay_seconds": _env_float("API_DELAY_SECONDS", 4.5),
        "http_timeout_seconds": _env_int("HTTP_TIMEOUT_SECONDS", 20),
        "state_file": os.environ.get("STATE_FILE", "predictions.json").strip() or "predictions.json",
        "scoreboard_file": os.environ.get("SCOREBOARD_FILE", "SCOREBOARD.md").strip() or "SCOREBOARD.md",
        "min_resolved_gate": 30,
        "target_resolved_gate": 50,
    }


def is_strict_gemini_model(model: str) -> bool:
    """
    Models that reject unsupported sampling/thinking params (temperature/top_p/top_k/MINIMAL).
    Applies to gemini-4-hydrogen and gemini-3.8-flash.
    """
    m = (model or "").lower()
    return "hydrogen" in m or m.startswith("gemini-4") or "3.8-flash" in m


# ---------------------------------------------------------------------------
# HTTP helpers (pure stdlib)
# ---------------------------------------------------------------------------

USER_AGENT = "manifold-paper-scanner/3.1 (+https://github.com)"


def http_get_text(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> str:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_get_json(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> Any:
    return json.loads(http_get_text(url, timeout=timeout, headers=headers))


def http_post_json(
    url: str,
    payload: dict[str, Any],
    timeout: int = 35,
    headers: dict[str, str] | None = None,
) -> Any:
    data = json.dumps(payload).encode("utf-8")
    req_headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


# ---------------------------------------------------------------------------
# Stage 0: Keyword pre-filter & Google News RSS
# ---------------------------------------------------------------------------

PERSONAL_OR_JOKES_RE = re.compile(
    r"(?:"
    r"\b(?:will|do|did|am|can|should|have|would|could)\s+i\b"
    r"|\bi(?:'ll|'m|'ve|'d|\s+will|\s+am|\s+get|\s+go|\s+win|\s+pass|\s+fail|\s+finish)\b"
    r"|\bmy\s+(?:friend|mom|dad|mother|father|wife|husband|gf|bf|girlfriend|boyfriend|"
    r"dog|cat|pet|exam|test|grade|gpa|class|job|boss|portfolio|account|market|bets?|"
    r"life|week|day|year|birthday|crush|date|car|phone|roommate|brother|sister)\b"
    r"|\b(?:this\s+market|free\s+mana|resolve(?:s)?\s+yes\s+if|like\s+this\s+(?:market|comment)|"
    r"coin\s*flip|shitpost|satire|parody|meme\s+market|for\s+fun|test\s+market|"
    r"arbitrage\s+me|random\s+number|\brng\b|personal\s+market|n/a\s+resolution)\b"
    r"|@[a-zA-Z0-9_]{2,}"
    r")",
    re.IGNORECASE,
)

STOPWORDS = {
    "will", "does", "did", "is", "are", "was", "were", "can", "could", "would", "should",
    "the", "a", "an", "in", "on", "at", "to", "for", "of", "by", "from", "with", "about",
    "before", "after", "during", "this", "that", "these", "those", "be", "been", "being",
    "have", "has", "had", "or", "and", "not", "more", "than", "less", "over", "under",
    "any", "new", "make", "get", "go", "end", "market", "question",
}


def keyword_reject_reason(question: str, description: str = "") -> str | None:
    q = (question or "").strip()
    if len(q) < 12:
        return "question_too_short"
    if PERSONAL_OR_JOKES_RE.search(q):
        return "keyword_personal_or_joke"
    desc_head = (description or "")[:300]
    if re.search(
        r"\b(?:personal\s+market|coin\s*flip|for\s+fun|resolves?\s+randomly|based\s+on\s+vibes)\b",
        desc_head,
        re.IGNORECASE,
    ):
        return "description_personal_or_subjective"
    return None


def build_news_query(question: str, max_words: int = 10) -> str:
    cleaned = re.sub(r"[^\w\s$%.'-]", " ", question or "")
    tokens = []
    for tok in cleaned.split():
        low = tok.lower().strip(".'-")
        if not low or (len(low) == 1 and not low.isdigit()):
            continue
        if low in STOPWORDS:
            continue
        tokens.append(tok.strip(".'-"))
        if len(tokens) >= max_words:
            break
    return " ".join(tokens)[:90] if tokens else (question or "").strip()[:80]


def parse_rss_headlines(xml_text: str, max_items: int = 6) -> list[dict[str, str]]:
    if not xml_text or not xml_text.strip():
        return []
    root = ET.fromstring(xml_text)
    items: list[dict[str, str]] = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        source = (item.findtext("source") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title:
            continue
        items.append({"title": title, "pub_date": pub_date, "source": source, "link": link})
        if len(items) >= max_items:
            break
    return items


def format_headlines_block(headlines: list[dict[str, str]]) -> str:
    if not headlines:
        return "(No Google News RSS headlines returned.)"
    lines = []
    for idx, h in enumerate(headlines, start=1):
        src = f" [{h['source']}]" if h.get("source") else ""
        pub = f" ({h['pub_date']})" if h.get("pub_date") else ""
        lines.append(f"{idx}. {h['title']}{src}{pub}")
    return "\n".join(lines)


def fetch_google_news_rss(question: str, max_items: int = 6, timeout: int = 15) -> tuple[str, list[dict[str, str]]]:
    query = build_news_query(question)
    encoded = urllib.parse.quote_plus(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    return query, parse_rss_headlines(http_get_text(url, timeout=timeout), max_items=max_items)


# ---------------------------------------------------------------------------
# Manifold CPMM math (binary cpmm-1 slippage & share calculation)
# ---------------------------------------------------------------------------

def cpmm_spot_prob(pool_yes: float, pool_no: float, p: float) -> float | None:
    if pool_yes <= 0 or pool_no <= 0 or not (0.0 < p < 1.0):
        return None
    denom = (1.0 - p) * pool_yes + p * pool_no
    if denom <= 0:
        return None
    return (p * pool_no) / denom


def estimate_cpmm_trade(
    pool_yes: float,
    pool_no: float,
    p: float,
    outcome: str,
    amount_mana: float,
) -> dict[str, float] | None:
    if amount_mana <= 0 or pool_yes <= 0 or pool_no <= 0 or not (0.0 < p < 1.0):
        return None
    outcome = outcome.upper()
    if outcome not in ("YES", "NO"):
        return None
    spot = cpmm_spot_prob(pool_yes, pool_no, p)
    if spot is None:
        return None

    y, n, b = float(pool_yes), float(pool_no), float(amount_mana)
    if outcome == "YES":
        n1 = n + b
        y1 = y * math.pow(n / n1, (1.0 - p) / p)
        shares = (y + b) - y1
        if shares <= 0:
            return None
        eff_price = b / shares
        prob_after = cpmm_spot_prob(y1, n1, p)
        slippage = eff_price - spot
    else:
        y1 = y + b
        n1 = n * math.pow(y / y1, p / (1.0 - p))
        shares = (n + b) - n1
        if shares <= 0:
            return None
        eff_price = b / shares
        prob_after = cpmm_spot_prob(y1, n1, p)
        slippage = eff_price - (1.0 - spot)

    if prob_after is None:
        return None

    return {
        "spot_prob": round(spot, 6),
        "shares": round(shares, 6),
        "effective_price": round(eff_price, 6),
        "prob_after": round(prob_after, 6),
        "slippage": round(max(slippage, 0.0), 6),
    }


def evaluate_edge_after_slippage(
    fair_prob: float,
    pool_yes: float,
    pool_no: float,
    p: float,
    bet_mana: float,
    min_edge: float,
) -> dict[str, Any]:
    bet_mana = round(min(max(float(bet_mana), 1.0), 5.0), 2)
    spot = cpmm_spot_prob(pool_yes, pool_no, p)
    if spot is None:
        return {"passes": False, "reason": "invalid_pool"}

    outcome = "YES" if fair_prob > spot else "NO"
    est = estimate_cpmm_trade(pool_yes, pool_no, p, outcome, bet_mana)
    if est is None:
        return {"passes": False, "reason": "slippage_math_failed"}

    target_prob = fair_prob if outcome == "YES" else (1.0 - fair_prob)
    edge_after_slippage = target_prob - est["effective_price"]
    raw_edge = abs(fair_prob - spot)
    passes = edge_after_slippage >= min_edge

    return {
        "passes": passes,
        "reason": "" if passes else f"edge_below_min({edge_after_slippage:+.3f} < {min_edge:.2f})",
        "outcome": outcome,
        "amount_mana": bet_mana,
        "shares": round(est["shares"], 4),
        "spot_prob": round(est["spot_prob"], 4),
        "effective_price": round(est["effective_price"], 4),
        "prob_after": round(est["prob_after"], 4),
        "slippage": round(est["slippage"], 4),
        "raw_edge": round(raw_edge, 4),
        "edge_after_slippage": round(edge_after_slippage, 4),
    }


# ---------------------------------------------------------------------------
# Gemini REST payload builder (strict Gemini 4 / 3.8-flash compatibility)
# ---------------------------------------------------------------------------

TRIAGE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "is_objective": {"type": "BOOLEAN"},
        "headlines_relevant": {"type": "BOOLEAN"},
        "skip_reason": {"type": "STRING"},
    },
    "required": ["is_objective", "headlines_relevant", "skip_reason"],
}

BLIND_ESTIMATE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "fair_prob": {"type": "NUMBER"},
        "confidence": {"type": "STRING", "enum": ["low", "med", "high"]},
        "evidence_quotes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "reasoning": {"type": "STRING"},
    },
    "required": ["fair_prob", "confidence", "evidence_quotes", "reasoning"],
}

DEVILS_ADVOCATE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "still_valid": {"type": "BOOLEAN"},
        "revised_fair_prob": {"type": "NUMBER"},
        "counter_arguments": {"type": "ARRAY", "items": {"type": "STRING"}},
        "verdict_reason": {"type": "STRING"},
    },
    "required": ["still_valid", "revised_fair_prob", "counter_arguments", "verdict_reason"],
}


def build_gemini_payload(model: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """
    Build a generateContent JSON payload.
    Omits temperature, top_p, top_k, topP, topK, thinkingConfig, thinking_budget,
    and MINIMAL thinking level for gemini-4-hydrogen and gemini-3.8-flash.
    """
    gen_cfg: dict[str, Any] = {
        "responseMimeType": "application/json",
        "responseSchema": schema,
    }
    if not is_strict_gemini_model(model):
        gen_cfg["temperature"] = 0.1

    return {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": gen_cfg,
    }


def _strip_json_fences(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty LLM response text")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _clamp_prob(val: Any) -> float:
    p = float(val)
    if math.isnan(p) or math.isinf(p):
        raise ValueError("Probability must be finite")
    return round(min(max(p, 0.01), 0.99), 4)


def parse_triage_json(raw_text: str) -> dict[str, Any]:
    data = json.loads(_strip_json_fences(raw_text))
    if not isinstance(data, dict):
        raise ValueError("Triage JSON must be an object")
    if not isinstance(data.get("is_objective"), bool) or not isinstance(data.get("headlines_relevant"), bool):
        raise ValueError("is_objective and headlines_relevant must be booleans")
    return {
        "is_objective": data["is_objective"],
        "headlines_relevant": data["headlines_relevant"],
        "skip_reason": re.sub(r"\s+", " ", str(data.get("skip_reason") or "").strip())[:240],
    }


def parse_blind_estimate_json(raw_text: str) -> dict[str, Any]:
    data = json.loads(_strip_json_fences(raw_text))
    if not isinstance(data, dict):
        raise ValueError("Blind estimate JSON must be an object")
    conf = str(data.get("confidence") or "").strip().lower()
    if conf not in ("low", "med", "high"):
        raise ValueError(f"Invalid confidence: {conf!r}")
    raw_quotes = data.get("evidence_quotes")
    if not isinstance(raw_quotes, list):
        raise ValueError("evidence_quotes must be a list")
    quotes = [re.sub(r"\s+", " ", str(q).strip())[:220] for q in raw_quotes if str(q).strip()]
    return {
        "fair_prob": _clamp_prob(data.get("fair_prob")),
        "confidence": conf,
        "evidence_quotes": quotes[:6],
        "reasoning": re.sub(r"\s+", " ", str(data.get("reasoning") or "").strip())[:500],
    }


def parse_devils_advocate_json(raw_text: str) -> dict[str, Any]:
    data = json.loads(_strip_json_fences(raw_text))
    if not isinstance(data, dict):
        raise ValueError("Devil's-advocate JSON must be an object")
    if not isinstance(data.get("still_valid"), bool):
        raise ValueError("still_valid must be boolean")
    raw_args = data.get("counter_arguments")
    if not isinstance(raw_args, list):
        raise ValueError("counter_arguments must be a list")
    args = [re.sub(r"\s+", " ", str(a).strip())[:240] for a in raw_args if str(a).strip()]
    return {
        "still_valid": data["still_valid"],
        "revised_fair_prob": _clamp_prob(data.get("revised_fair_prob")),
        "counter_arguments": args[:6],
        "verdict_reason": re.sub(r"\s+", " ", str(data.get("verdict_reason") or "").strip())[:400],
    }


# ---------------------------------------------------------------------------
# Stage Prompts
# ---------------------------------------------------------------------------

def build_triage_prompt(
    question: str,
    description: str,
    close_time_iso: str,
    headlines: list[dict[str, str]],
) -> str:
    desc_trimmed = (description or "").strip()[:1400] or "(No description provided.)"
    return (
        "You are a strict prediction market triage filter.\n"
        "Decide whether this market is:\n"
        "1. is_objective: true ONLY if it has clear, verifiable, non-personal resolution criteria "
        "(no jokes, memes, personal life questions, or creator-vibes resolution).\n"
        "2. headlines_relevant: true ONLY if at least one of the Google News RSS headlines below "
        "actually discusses the same entity/event as the market question.\n"
        "Return strict JSON with is_objective (bool), headlines_relevant (bool), skip_reason (string).\n\n"
        f"QUESTION: {question}\n"
        f"CLOSE DATE (UTC): {close_time_iso}\n"
        f"DESCRIPTION:\n{desc_trimmed}\n\n"
        f"GOOGLE NEWS RSS HEADLINES:\n{format_headlines_block(headlines)}\n"
    )


def build_blind_prompt(
    question: str,
    description: str,
    close_time_iso: str,
    headlines: list[dict[str, str]],
) -> str:
    """
    Shared BLIND prompt for Stage 2a (Hydrogen) and optional Stage 2b (3.8-Flash).
    Intentionally accepts NO market probability and NO other model's output!
    """
    desc_trimmed = (description or "").strip()[:1800] or "(No description provided.)"
    return (
        "You are a calibrated superforecaster making an independent BLIND probability estimate.\n"
        "You have NOT been shown any market price or any other model's forecast. "
        "Estimate the true probability that this binary question resolves YES using ONLY the text below.\n\n"
        "STRICT RULES:\n"
        "1. Rely ONLY on the question, description, close date, and Google News RSS headlines.\n"
        "2. evidence_quotes MUST contain exact short snippets copied from the RSS headlines/dates "
        "below that support your estimate. If none genuinely support it, return [] and confidence=\"low\".\n"
        "3. Do NOT guess wildly on missing facts. Set confidence=\"low\" if evidence is weak or stale.\n"
        "4. Return strict JSON: fair_prob (0.01-0.99), confidence (low/med/high), "
        "evidence_quotes (string[]), reasoning (concise logical derivation).\n\n"
        f"QUESTION: {question}\n"
        f"CLOSE DATE (UTC): {close_time_iso}\n"
        f"DESCRIPTION:\n{desc_trimmed}\n\n"
        f"GOOGLE NEWS RSS HEADLINES:\n{format_headlines_block(headlines)}\n"
    )


def build_devils_advocate_prompt(
    question: str,
    description: str,
    close_time_iso: str,
    headlines: list[dict[str, str]],
    market_prob: float,
    hydrogen_prob: float,
    flash_prob: float | None,
    estimate_prob: float,
    evidence_quotes: list[str],
    hydrogen_reasoning: str,
) -> str:
    """Stage 4 skeptic prompt: reveals Manifold price + blind forecast(s) after Stage 3 triggers."""
    desc_trimmed = (description or "").strip()[:1800] or "(No description provided.)"
    ev_block = "\n".join(f"- {q}" for q in evidence_quotes) or "(None)"
    if flash_prob is not None:
        model_block = (
            f"BLIND HYDROGEN ESTIMATE (YES): {hydrogen_prob:.4f} ({hydrogen_prob:.1%})\n"
            f"BLIND 3.8-FLASH ESTIMATE (YES): {flash_prob:.4f} ({flash_prob:.1%})\n"
            f"WEIGHTED ENSEMBLE ESTIMATE (YES): {estimate_prob:.4f} ({estimate_prob:.1%})\n"
        )
    else:
        model_block = f"BLIND HYDROGEN ESTIMATE (YES): {hydrogen_prob:.4f} ({hydrogen_prob:.1%})\n"

    return (
        "Assume Manifold's current price is right and the blind estimate is wrong.\n"
        "Act strictly as a skeptic and devil's advocate. Check for:\n"
        "- wording traps or subtle resolution criteria\n"
        "- missing context or base-rate errors\n"
        "- close-date misreads\n"
        "- stale or misread RSS headlines\n"
        "- unsupported logical leaps\n\n"
        "Return strict JSON:\n"
        "- still_valid (bool): true ONLY if a meaningful mispricing survives skeptical scrutiny.\n"
        "- revised_fair_prob (0.01-0.99): updated calibrated YES probability.\n"
        "- counter_arguments (string[]): specific reasons the blind estimate could be wrong.\n"
        "- verdict_reason (string): 1-2 sentence final decision.\n\n"
        f"MANIFOLD CURRENT PROBABILITY (YES): {market_prob:.4f} ({market_prob:.1%})\n"
        f"{model_block}"
        f"HYDROGEN REASONING: {hydrogen_reasoning}\n"
        f"EVIDENCE CITED:\n{ev_block}\n\n"
        f"QUESTION: {question}\n"
        f"CLOSE DATE (UTC): {close_time_iso}\n"
        f"DESCRIPTION:\n{desc_trimmed}\n\n"
        f"GOOGLE NEWS RSS HEADLINES:\n{format_headlines_block(headlines)}\n"
    )


def call_gemini_json(
    api_key: str,
    model: str,
    prompt: str,
    schema: dict[str, Any],
    timeout: int = 40,
) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model)}:generateContent"
    payload = build_gemini_payload(model, prompt, schema)
    resp = http_post_json(
        url,
        payload,
        timeout=timeout,
        headers={"x-goog-api-key": api_key},
    )
    candidates = resp.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {json.dumps(resp)[:260]}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))


# ---------------------------------------------------------------------------
# Separate Daily Budget Trackers (Hydrogen & optional 3.8-Flash)
# ---------------------------------------------------------------------------

def get_usage_today(state: dict[str, Any], bucket: str, today_utc: str) -> int:
    usage = state.get(bucket) or {}
    return int(usage.get("calls") or 0) if usage.get("date_utc") == today_utc else 0


def can_call_budget(
    state: dict[str, Any],
    bucket: str,
    today_utc: str,
    calls_this_run: int,
    max_per_run: int,
    max_per_day: int,
) -> bool:
    if calls_this_run >= max_per_run:
        return False
    return get_usage_today(state, bucket, today_utc) < max_per_day


def record_budget_call(state: dict[str, Any], bucket: str, today_utc: str) -> int:
    usage = state.get(bucket) or {}
    if usage.get("date_utc") != today_utc:
        usage = {"date_utc": today_utc, "calls": 0}
    usage["calls"] = int(usage.get("calls") or 0) + 1
    state[bucket] = usage
    return usage["calls"]


# ---------------------------------------------------------------------------
# Stage 3 (Hydrogen-Only OR Optional Flash Ensemble Gate) & Stage 4 Gate
# ---------------------------------------------------------------------------

def compute_weighted_ensemble(hydrogen_prob: float, flash_prob: float, hydrogen_weight: float = 0.60) -> float:
    w = min(max(float(hydrogen_weight), 0.0), 1.0)
    return round(w * float(hydrogen_prob) + (1.0 - w) * float(flash_prob), 4)


def evaluate_stage3_gate(
    hydrogen: dict[str, Any],
    flash: dict[str, Any] | None,
    pool_yes: float,
    pool_no: float,
    p: float,
    bet_mana: float,
    min_edge: float,
    max_disagreement: float,
    hydrogen_weight: float,
) -> dict[str, Any]:
    h_prob = float(hydrogen["fair_prob"])
    if flash is not None:
        f_prob = float(flash["fair_prob"])
        disagreement: float | None = round(abs(h_prob - f_prob), 4)
        ensemble_prob = compute_weighted_ensemble(h_prob, f_prob, hydrogen_weight)
    else:
        disagreement = None
        ensemble_prob = h_prob

    base_info: dict[str, Any] = {
        "disagreement": disagreement,
        "ensemble_prob": ensemble_prob,
    }

    if disagreement is not None and disagreement > max_disagreement:
        return {
            **base_info,
            "passes": False,
            "reason": f"model_disagreement({disagreement:.3f} > {max_disagreement:.2f})",
        }
    if not hydrogen.get("evidence_quotes"):
        return {**base_info, "passes": False, "reason": "no_evidence_quotes"}
    if hydrogen.get("confidence") == "low":
        return {**base_info, "passes": False, "reason": "hydrogen_confidence_low"}

    edge_info = evaluate_edge_after_slippage(
        ensemble_prob, pool_yes, pool_no, p, bet_mana, min_edge
    )
    return {**base_info, **edge_info}


def evaluate_stage4_trade_gate(
    review: dict[str, Any],
    pool_yes: float,
    pool_no: float,
    p: float,
    bet_mana: float,
    min_edge: float,
) -> dict[str, Any]:
    if not review.get("still_valid"):
        return {"action": "skip", "reason": "devils_advocate_rejected"}
    edge_info = evaluate_edge_after_slippage(
        review["revised_fair_prob"], pool_yes, pool_no, p, bet_mana, min_edge
    )
    if not edge_info["passes"]:
        return {"action": "skip", "reason": f"post_review_{edge_info['reason']}", **edge_info}
    return {"action": "trade", **edge_info}


# ---------------------------------------------------------------------------
# Manifold API helpers
# ---------------------------------------------------------------------------

def fetch_new_binary_candidates(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    base = cfg["manifold_api_base"]
    now_ms = int(time.time() * 1000)
    cutoff_ms = now_ms - (cfg["max_age_hours"] * 3600 * 1000)
    min_liq = int(math.floor(cfg["min_liquidity"]))

    params = urllib.parse.urlencode({
        "term": "",
        "sort": "newest",
        "filter": "open",
        "contractType": "BINARY",
        "liquidity": str(max(min_liq, 0)),
        "limit": "100",
    })
    markets = http_get_json(f"{base}/search-markets?{params}", timeout=cfg["http_timeout_seconds"])
    if not isinstance(markets, list):
        return []

    filtered: list[dict[str, Any]] = []
    for m in markets:
        if not isinstance(m, dict):
            continue
        if m.get("outcomeType") != "BINARY" or m.get("mechanism") != "cpmm-1":
            continue
        if m.get("isResolved"):
            continue
        if int(m.get("createdTime") or 0) < cutoff_ms:
            continue
        close_ms = int(m.get("closeTime") or 0)
        if close_ms and close_ms <= now_ms:
            continue
        if int(m.get("uniqueBettorCount") or 0) > cfg["max_traders"]:
            continue
        if float(m.get("totalLiquidity") or 0.0) < cfg["min_liquidity"]:
            continue
        if m.get("token") not in (None, "MANA"):
            continue
        filtered.append(m)
    return filtered


def fetch_market_detail(base: str, market_id: str, timeout: int = 20) -> dict[str, Any]:
    return http_get_json(f"{base}/market/{urllib.parse.quote(market_id)}", timeout=timeout)


def place_live_bet(
    base: str,
    api_key: str,
    market_id: str,
    outcome: str,
    amount_mana: float,
    timeout: int = 20,
) -> dict[str, Any]:
    if not api_key:
        raise RuntimeError("MANIFOLD_API_KEY is required when DRY_RUN=0")
    safe_amount = round(min(max(float(amount_mana), 1.0), 5.0), 2)
    return http_post_json(
        f"{base}/bet",
        {"contractId": market_id, "outcome": outcome.upper(), "amount": safe_amount},
        timeout=timeout,
        headers={"Authorization": f"Key {api_key}"},
    )


# ---------------------------------------------------------------------------
# Resolution, Brier Scoring & P/L Math
# ---------------------------------------------------------------------------

def resolve_prediction_record(rec: dict[str, Any], market: dict[str, Any], now_iso: str) -> bool:
    if rec.get("status") != "open" or not market.get("isResolved"):
        return False

    resolution = str(market.get("resolution") or "").upper()
    rec["resolution"] = resolution
    rec["resolved_at_utc"] = now_iso

    if resolution in ("CANCEL", "N/A"):
        rec["status"] = "canceled"
        rec["outcome_prob"] = None
        for k in ("brier_hydrogen", "brier_flash", "brier_ensemble", "brier_revised", "brier_market"):
            rec[k] = None
        rec["pnl_mana"] = 0.0 if rec.get("traded") else None
        return True

    if resolution == "YES":
        y = 1.0
    elif resolution == "NO":
        y = 0.0
    elif resolution == "MKT":
        y = min(max(float(market.get("resolutionProbability")), 0.0), 1.0)
    else:
        rec["status"] = "canceled"
        rec["outcome_prob"] = None
        rec["pnl_mana"] = 0.0 if rec.get("traded") else None
        return True

    rec["status"] = "resolved"
    rec["outcome_prob"] = round(y, 4)

    def _brier(val: Any) -> float | None:
        return round((float(val) - y) ** 2, 5) if val is not None else None

    rec["brier_hydrogen"] = _brier(rec.get("hydrogen_prob"))
    rec["brier_flash"] = _brier(rec.get("flash_prob"))
    rec["brier_ensemble"] = _brier(rec.get("ensemble_prob"))
    rec["brier_revised"] = _brier(rec.get("revised_fair_prob"))
    rec["brier_market"] = _brier(rec.get("market_prob"))

    if rec.get("traded"):
        stake = float(rec.get("amount_mana") or 0.0)
        shares = float(rec.get("shares") or 0.0)
        side = str(rec.get("outcome") or "").upper()
        payout = (y * shares) if side == "YES" else ((1.0 - y) * shares)
        rec["pnl_mana"] = round(payout - stake, 4)
    else:
        rec["pnl_mana"] = None
    return True


def _mean(vals: list[float]) -> float | None:
    return (sum(vals) / len(vals)) if vals else None


def compute_scoreboard_metrics(state: dict[str, Any]) -> dict[str, Any]:
    preds = list((state.get("predictions") or {}).values())
    open_recs = [r for r in preds if r.get("status") == "open"]
    resolved_recs = [r for r in preds if r.get("status") == "resolved"]
    canceled_recs = [r for r in preds if r.get("status") == "canceled"]

    resolved_traded = [r for r in resolved_recs if r.get("traded")]
    open_traded = [r for r in open_recs if r.get("traded")]

    h_pool = [r for r in resolved_recs if r.get("brier_hydrogen") is not None]
    f_pool = [r for r in resolved_recs if r.get("brier_flash") is not None]
    ens_pool = [r for r in resolved_recs if r.get("brier_ensemble") is not None]
    dc_pool = [r for r in resolved_recs if r.get("brier_revised") is not None and r.get("brier_hydrogen") is not None]

    total_staked = sum(float(r.get("amount_mana") or 0.0) for r in resolved_traded)
    total_pnl = sum(float(r.get("pnl_mana") or 0.0) for r in resolved_traded)
    wins = sum(1 for r in resolved_traded if float(r.get("pnl_mana") or 0.0) > 0)

    avg_h = _mean([float(r["brier_hydrogen"]) for r in h_pool])
    avg_mkt_h = _mean([float(r["brier_market"]) for r in h_pool])

    return {
        "total_logged": len(preds),
        "open_count": len(open_recs),
        "open_traded_count": len(open_traded),
        "resolved_count": len(resolved_recs),
        "resolved_traded_count": len(resolved_traded),
        "canceled_count": len(canceled_recs),
        "h_n": len(h_pool),
        "f_n": len(f_pool),
        "ens_n": len(ens_pool),
        "dc_n": len(dc_pool),
        "brier_h_all": avg_h,
        "brier_f_all": _mean([float(r["brier_flash"]) for r in f_pool]),
        "brier_ens_all": _mean([float(r["brier_ensemble"]) for r in ens_pool]),
        "brier_mkt_all": avg_mkt_h,
        "delta_h_vs_mkt": (avg_h - avg_mkt_h) if (avg_h is not None and avg_mkt_h is not None) else None,
        "brier_h_dc": _mean([float(r["brier_hydrogen"]) for r in dc_pool]),
        "brier_rev_dc": _mean([float(r["brier_revised"]) for r in dc_pool]),
        "brier_mkt_dc": _mean([float(r["brier_market"]) for r in dc_pool]),
        "wins": wins,
        "win_rate_pct": (wins / len(resolved_traded) * 100.0) if resolved_traded else None,
        "total_staked": round(total_staked, 2),
        "total_pnl": round(total_pnl, 2),
        "roi_pct": (total_pnl / total_staked * 100.0) if total_staked > 0 else None,
    }


def _fmt(val: float | None, digits: int = 4, suffix: str = "", signed: bool = False) -> str:
    return "—" if val is None else f"{val:{'+' if signed else ''}.{digits}f}{suffix}"


def _md_escape(text: str, max_len: int = 64) -> str:
    s = re.sub(r"\s+", " ", (text or "").replace("|", "/")).strip()
    return (s[: max_len - 1] + "…") if len(s) > max_len else s


def render_scoreboard_md(state: dict[str, Any], cfg: dict[str, Any]) -> str:
    m = compute_scoreboard_metrics(state)
    gate_min = cfg["min_resolved_gate"]
    gate_target = cfg["target_resolved_gate"]
    gate_met = m["resolved_traded_count"] >= gate_min and (m["roi_pct"] or -1.0) > 0 and m["total_pnl"] > 0
    mode_label = "PAPER (`DRY_RUN=1`)" if cfg["dry_run"] else "LIVE (`DRY_RUN=0`)"
    hu = state.get("hydrogen_usage") or {}
    fu = state.get("flash_usage") or {}

    strat_label = (
        f"60/40 Ensemble (`{cfg['hydrogen_model']}` + `{cfg['flash_model']}`)"
        if cfg["enable_flash_ensemble"]
        else f"Hydrogen Only (`{cfg['hydrogen_model']}`)"
    )

    lines = [
        "# Manifold Low-Trader Scanner — Public Scoreboard",
        "",
        f"**Mode:** {mode_label} | **Strategy:** {strat_label} | **Triage:** `{cfg['triage_model']}`",
        "",
        f"**Settings:** Clip `Ṁ{cfg['default_bet_mana']:.2f}` | `MIN_LIQUIDITY={cfg['min_liquidity']:.0f}` | "
        f"`MIN_EDGE={cfg['min_edge']:.2f}` | **Last Run (UTC):** {state.get('last_run_utc') or 'Never'} (#{state.get('runs', 0)})",
        "",
        f"**Daily Quotas (UTC):** Hydrogen `{hu.get('calls', 0)}/{cfg['max_hydrogen_calls_per_day']}` ({hu.get('date_utc') or '—'})"
        + (f" | Flash 3.8 `{fu.get('calls', 0)}/{cfg['max_flash_calls_per_day']}` ({fu.get('date_utc') or '—'})" if cfg["enable_flash_ensemble"] else " | Flash 3.8 Ensemble: `OFF`"),
        "",
        "## Primary Graduation Gate (`DRY_RUN=0` Decision Metric)",
        "",
        f"**Progress:** `{m['resolved_traded_count']} / {gate_min}–{gate_target}` resolved paper trades"
        + (" — **POSITIVE ROI & 30+ RESOLVED (READY FOR REVIEW)**" if gate_met else " — keep `DRY_RUN=\"1\"` until 30–50 resolve with positive post-slippage ROI% & Net Ṁ P/L."),
        "",
        "| Primary Metric | Value |",
        "| :--- | ---: |",
        f"| **Realized Post-Slippage ROI%** | **{_fmt(m['roi_pct'], 1, '%', signed=True)}** |",
        f"| **Net Simulated Ṁ P/L** | **Ṁ{_fmt(m['total_pnl'], 2, signed=True)}** |",
        f"| Total Simulated Staked | Ṁ{m['total_staked']:.2f} |",
        f"| Simulated Win Rate | {_fmt(m['win_rate_pct'], 1, '%')} ({m['wins']}/{m['resolved_traded_count']}) |",
        f"| Logged (Total / Open / Resolved / Canceled) | {m['total_logged']} / {m['open_count']} / {m['resolved_count']} / {m['canceled_count']} |",
        f"| Simulated Trades (Open / Resolved) | {m['open_traded_count']} / {m['resolved_traded_count']} |",
        "",
        "## Reference Brier Scores (Lower Is Better — Selection-Bias Caveat)",
        "",
        "> *Note: Filtered Brier Δ computed only on traded `>=12pp` edge bets suffers from selection bias and is shown for reference only. Use **Realized Post-Slippage ROI% & Net Ṁ P/L** above as the primary `DRY_RUN=0` gate.*",
        "",
        "| Model | All Resolved (n) | Stage-4 Subset (n=" + str(m["dc_n"]) + ") |",
        "| :--- | ---: | ---: |",
        f"| Blind Hydrogen (`{cfg['hydrogen_model']}`) | {_fmt(m['brier_h_all'])} ({m['h_n']}) | {_fmt(m['brier_h_dc'])} |",
        f"| Blind 3.8 Flash (`{cfg['flash_model']}`) | {_fmt(m['brier_f_all'])} ({m['f_n']}) | — |",
        f"| Active Stage-3 Estimate (Hydrogen or Ensemble) | {_fmt(m['brier_ens_all'])} ({m['ens_n']}) | — |",
        f"| Revised Hydrogen (Post Devil's-Advocate) | — | {_fmt(m['brier_rev_dc'])} |",
        f"| Manifold Crowd Entry Odds | {_fmt(m['brier_mkt_all'])} ({m['h_n']}) | {_fmt(m['brier_mkt_dc'])} |",
        f"| Raw Hydrogen Δ vs Manifold (ref only) | {_fmt(m['delta_h_vs_mkt'], 4, signed=True)} | — |",
        "",
    ]

    preds = list((state.get("predictions") or {}).values())
    open_traded = sorted(
        [r for r in preds if r.get("status") == "open" and r.get("traded")],
        key=lambda r: r.get("created_at_utc", ""),
        reverse=True,
    )
    resolved = sorted(
        [r for r in preds if r.get("status") == "resolved"],
        key=lambda r: r.get("resolved_at_utc", ""),
        reverse=True,
    )

    lines.append("## Open Simulated Positions")
    lines.append("")
    if not open_traded:
        lines.append("_No open simulated positions yet._")
    else:
        lines.append("| Market | Side | Mkt | H | F | Rev | Fill | Edge | Stake |")
        lines.append("| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for r in open_traded[:25]:
            title = _md_escape(r.get("question", ""), 44)
            link = f"[{title}]({r['url']})" if r.get("url") else title
            f_s = f"{float(r['flash_prob']):.0%}" if r.get("flash_prob") is not None else "—"
            rev_s = f"{float(r['revised_fair_prob']):.0%}" if r.get("revised_fair_prob") is not None else "—"
            lines.append(
                f"| {link} | {r.get('outcome')} | {float(r['market_prob']):.0%} | "
                f"{float(r['hydrogen_prob']):.0%} | {f_s} | {rev_s} | "
                f"{float(r['effective_price']):.0%} | {float(r['edge_after_slippage']):+.1%} | "
                f"Ṁ{float(r['amount_mana']):.2f} |"
            )
    lines.append("")

    lines.append("## Recent Resolved Predictions")
    lines.append("")
    if not resolved:
        lines.append("_No resolved predictions yet._")
    else:
        lines.append("| Market | Res | Side | Mkt | H | F | Rev | Ṁ P/L |")
        lines.append("| :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: |")
        for r in resolved[:30]:
            title = _md_escape(r.get("question", ""), 44)
            link = f"[{title}]({r['url']})" if r.get("url") else title
            side = r.get("outcome") if r.get("traded") else "skip"
            f_s = f"{float(r['flash_prob']):.0%}" if r.get("flash_prob") is not None else "—"
            rev_s = f"{float(r['revised_fair_prob']):.0%}" if r.get("revised_fair_prob") is not None else "—"
            pnl_s = f"Ṁ{float(r['pnl_mana']):+.2f}" if r.get("pnl_mana") is not None else "—"
            lines.append(
                f"| {link} | {r.get('resolution')} | {side} | "
                f"{float(r['market_prob']):.0%} | {float(r['hydrogen_prob']):.0%} | "
                f"{f_s} | {rev_s} | {pnl_s} |"
            )
    lines.append("")

    last_skipped = state.get("last_run_skipped") or []
    lines.append("## Latest Run Skipped Candidates")
    lines.append("")
    if not last_skipped:
        lines.append("_None logged in the latest run._")
    else:
        lines.append("| Question | Stage / Reason |")
        lines.append("| :--- | :--- |")
        for s in last_skipped[:20]:
            lines.append(f"| {_md_escape(s.get('question', ''), 66)} | `{_md_escape(s.get('reason', ''), 48)}` |")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# State persistence (JSON only; no CSVs)
# ---------------------------------------------------------------------------

def load_state(path: str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {
            "version": 3,
            "runs": 0,
            "last_run_utc": None,
            "hydrogen_usage": {"date_utc": None, "calls": 0},
            "flash_usage": {"date_utc": None, "calls": 0},
            "predictions": {},
            "last_run_skipped": [],
        }
    with p.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Corrupt state file: {path}")
    data.setdefault("version", 3)
    data.setdefault("runs", 0)
    data.setdefault("last_run_utc", None)
    data.setdefault("hydrogen_usage", {"date_utc": None, "calls": 0})
    data.setdefault("flash_usage", {"date_utc": None, "calls": 0})
    data.setdefault("predictions", {})
    data.setdefault("last_run_skipped", [])
    return data


def save_state(path: str, state: dict[str, Any]) -> None:
    p = Path(path)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=False)
        f.write("\n")
    tmp.replace(p)


def ms_to_iso(ms: int | float | None) -> str:
    if not ms:
        return "Unknown"
    return dt.datetime.fromtimestamp(float(ms) / 1000.0, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _is_rate_limit_error(exc: Exception) -> bool:
    return isinstance(exc, urllib.error.HTTPError) and exc.code == 429


# ---------------------------------------------------------------------------
# Main scanner workflow
# ---------------------------------------------------------------------------

def run_scanner(cfg: dict[str, Any]) -> int:
    now_dt = dt.datetime.now(dt.timezone.utc)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    today_utc = now_dt.strftime("%Y-%m-%d")

    mode_str = "ENSEMBLE" if cfg["enable_flash_ensemble"] else "HYDROGEN_ONLY"
    print(
        f"[INFO] Scan start {now_iso} | DRY_RUN={cfg['dry_run']} | mode={mode_str} | "
        f"clip=Ṁ{cfg['default_bet_mana']:.2f} | triage={cfg['triage_model']} | H={cfg['hydrogen_model']}"
    )

    if not cfg["gemini_api_key"]:
        print("[ERROR] GEMINI_API_KEY is not set. Add it to GitHub Secrets.", file=sys.stderr)
        return 1
    if not cfg["dry_run"] and not cfg["manifold_api_key"]:
        print("[ERROR] DRY_RUN=0 requires MANIFOLD_API_KEY secret.", file=sys.stderr)
        return 1

    state = load_state(cfg["state_file"])
    predictions: dict[str, Any] = state["predictions"]

    # Refresh open predictions for resolutions.
    resolved_now = 0
    for mid, rec in list(predictions.items()):
        if rec.get("status") != "open":
            continue
        try:
            detail = fetch_market_detail(cfg["manifold_api_base"], mid, timeout=cfg["http_timeout_seconds"])
            if resolve_prediction_record(rec, detail, now_iso):
                resolved_now += 1
                print(f"[RESOLVED] {mid} -> {rec.get('resolution')} (pnl={rec.get('pnl_mana')})")
        except Exception as exc:
            print(f"[WARN] Could not refresh market {mid}: {exc}")
    print(f"[INFO] Open predictions checked; newly resolved/canceled: {resolved_now}")

    # Stage 0 — Python pre-filter (0 API calls).
    try:
        candidates = fetch_new_binary_candidates(cfg)
    except Exception as exc:
        print(f"[ERROR] Failed to fetch Manifold markets: {exc}", file=sys.stderr)
        return 1
    print(f"[INFO] Stage 0 raw candidates: {len(candidates)}")

    skipped_log: list[dict[str, str]] = []
    triage_calls = 0
    h_calls_run = 0
    f_calls_run = 0
    new_trades = 0
    api_429_stop = False

    for m in candidates:
        if api_429_stop:
            break
        mid = str(m.get("id") or "")
        question = str(m.get("question") or "").strip()
        if not mid or mid in predictions:
            continue

        kw_reason = keyword_reject_reason(question, "")
        if kw_reason:
            skipped_log.append({"question": question, "reason": f"s0:{kw_reason}"})
            continue

        if triage_calls >= cfg["max_triage_per_run"]:
            break
        if not can_call_budget(
            state, "hydrogen_usage", today_utc, h_calls_run,
            cfg["max_hydrogen_calls_per_run"], cfg["max_hydrogen_calls_per_day"]
        ):
            print("[INFO] Hydrogen budget exhausted; stopping new scans.")
            break
        if cfg["enable_flash_ensemble"] and not can_call_budget(
            state, "flash_usage", today_utc, f_calls_run,
            cfg["max_flash_calls_per_run"], cfg["max_flash_calls_per_day"]
        ):
            print("[INFO] 3.8-Flash budget exhausted; stopping new scans.")
            break

        try:
            detail = fetch_market_detail(cfg["manifold_api_base"], mid, timeout=cfg["http_timeout_seconds"])
        except Exception as exc:
            skipped_log.append({"question": question, "reason": f"s0:detail_error:{type(exc).__name__}"})
            continue

        desc = str(detail.get("textDescription") or "")
        kw_reason2 = keyword_reject_reason(question, desc)
        if kw_reason2:
            skipped_log.append({"question": question, "reason": f"s0:{kw_reason2}"})
            continue

        pool = detail.get("pool") or {}
        pool_yes = float(pool.get("YES") or 0.0)
        pool_no = float(pool.get("NO") or 0.0)
        p_param = float(detail.get("p") or 0.5)
        spot = cpmm_spot_prob(pool_yes, pool_no, p_param)
        if spot is None:
            skipped_log.append({"question": question, "reason": "s0:invalid_pool"})
            continue

        try:
            news_query, headlines = fetch_google_news_rss(
                question, max_items=cfg["max_rss_headlines"], timeout=cfg["http_timeout_seconds"]
            )
        except Exception as exc:
            print(f"[WARN] RSS fetch failed for {mid}: {exc}")
            skipped_log.append({"question": question, "reason": "s0:rss_fetch_failed"})
            continue

        if not headlines:
            skipped_log.append({"question": question, "reason": "s0:no_rss_headlines"})
            continue

        close_iso = ms_to_iso(detail.get("closeTime"))

        # Stage 1 — gemini-3.5-flash-lite triage.
        if triage_calls > 0 and cfg["api_delay_seconds"] > 0:
            time.sleep(cfg["api_delay_seconds"])
        triage_calls += 1
        try:
            triage_raw = call_gemini_json(
                cfg["gemini_api_key"],
                cfg["triage_model"],
                build_triage_prompt(question, desc, close_iso, headlines),
                TRIAGE_SCHEMA,
                timeout=25,
            )
            triage = parse_triage_json(triage_raw)
        except Exception as exc:
            if _is_rate_limit_error(exc):
                print("[WARN] Stage 1 hit HTTP 429; stopping gracefully.")
                api_429_stop = True
                break
            skipped_log.append({"question": question, "reason": f"s1:error:{type(exc).__name__}"})
            continue

        if not triage["is_objective"] or not triage["headlines_relevant"]:
            why = "non_objective" if not triage["is_objective"] else "irrelevant_rss"
            skipped_log.append({"question": question, "reason": f"s1:{why}"})
            print(f"[SKIP S1] {mid} ({why}) | {triage['skip_reason']}")
            continue

        if not can_call_budget(
            state, "hydrogen_usage", today_utc, h_calls_run,
            cfg["max_hydrogen_calls_per_run"], cfg["max_hydrogen_calls_per_day"]
        ):
            break

        blind_prompt = build_blind_prompt(question, desc, close_iso, headlines)

        # Stage 2a — Blind gemini-4-hydrogen (NO Manifold prob shown!).
        time.sleep(cfg["api_delay_seconds"])
        h_calls_run += 1
        record_budget_call(state, "hydrogen_usage", today_utc)
        try:
            h_raw = call_gemini_json(
                cfg["gemini_api_key"], cfg["hydrogen_model"], blind_prompt, BLIND_ESTIMATE_SCHEMA, timeout=45
            )
            hydrogen = parse_blind_estimate_json(h_raw)
        except Exception as exc:
            if _is_rate_limit_error(exc):
                print("[WARN] Stage 2a Hydrogen hit HTTP 429; stopping gracefully.")
                api_429_stop = True
                break
            skipped_log.append({"question": question, "reason": f"s2a:error:{type(exc).__name__}"})
            continue

        # Stage 2b — Optional Blind gemini-3.8-flash (only when ENABLE_FLASH_ENSEMBLE="1").
        flash: dict[str, Any] | None = None
        if cfg["enable_flash_ensemble"]:
            if not can_call_budget(
                state, "flash_usage", today_utc, f_calls_run,
                cfg["max_flash_calls_per_run"], cfg["max_flash_calls_per_day"]
            ):
                print("[INFO] 3.8-Flash budget exhausted before Stage 2b; stopping.")
                break
            time.sleep(cfg["api_delay_seconds"])
            f_calls_run += 1
            record_budget_call(state, "flash_usage", today_utc)
            try:
                f_raw = call_gemini_json(
                    cfg["gemini_api_key"], cfg["flash_model"], blind_prompt, BLIND_ESTIMATE_SCHEMA, timeout=45
                )
                flash = parse_blind_estimate_json(f_raw)
            except Exception as exc:
                if _is_rate_limit_error(exc):
                    print("[WARN] Stage 2b Flash hit HTTP 429; stopping gracefully.")
                    api_429_stop = True
                    break
                skipped_log.append({"question": question, "reason": f"s2b:error:{type(exc).__name__}"})
                continue

        # Stage 3 — Edge & CPMM Slippage Gate (+ agreement gate only if Flash ensemble enabled).
        s3 = evaluate_stage3_gate(
            hydrogen, flash, pool_yes, pool_no, p_param,
            cfg["default_bet_mana"], cfg["min_edge"],
            cfg["max_model_disagreement"], cfg["ensemble_hydrogen_weight"],
        )

        record: dict[str, Any] = {
            "market_id": mid,
            "question": question,
            "url": str(detail.get("url") or m.get("url") or f"https://manifold.markets/embed/{mid}"),
            "created_at_utc": now_iso,
            "market_created_utc": ms_to_iso(detail.get("createdTime")),
            "close_utc": close_iso,
            "unique_bettors": int(detail.get("uniqueBettorCount") or m.get("uniqueBettorCount") or 0),
            "liquidity_mana": round(float(detail.get("totalLiquidity") or m.get("totalLiquidity") or 0.0), 2),
            "market_prob": round(spot, 4),
            "rss_query": news_query,
            "rss_count": len(headlines),
            "triage_reason": triage["skip_reason"],
            "enable_flash_ensemble": cfg["enable_flash_ensemble"],
            "hydrogen_prob": hydrogen["fair_prob"],
            "hydrogen_confidence": hydrogen["confidence"],
            "evidence_quotes": hydrogen["evidence_quotes"],
            "hydrogen_reasoning": hydrogen["reasoning"],
            "flash_prob": flash["fair_prob"] if flash else None,
            "flash_confidence": flash["confidence"] if flash else None,
            "flash_evidence_quotes": flash["evidence_quotes"] if flash else [],
            "flash_reasoning": flash["reasoning"] if flash else "",
            "disagreement": s3["disagreement"],
            "ensemble_prob": s3["ensemble_prob"],
            "stage3_passed": bool(s3["passes"]),
            "devils_advocate_ran": False,
            "still_valid": None,
            "revised_fair_prob": None,
            "counter_arguments": [],
            "verdict_reason": "",
            "status": "open",
            "traded": False,
            "dry_run": cfg["dry_run"],
            "outcome": None,
            "amount_mana": 0.0,
            "shares": 0.0,
            "effective_price": None,
            "slippage": None,
            "edge_after_slippage": s3.get("edge_after_slippage"),
            "resolution": None,
            "outcome_prob": None,
            "resolved_at_utc": None,
            "brier_hydrogen": None,
            "brier_flash": None,
            "brier_ensemble": None,
            "brier_revised": None,
            "brier_market": None,
            "pnl_mana": None,
            "live_bet_id": None,
        }

        if not s3["passes"]:
            skipped_log.append({"question": question, "reason": f"s3:{s3['reason']}"})
            print(
                f"[SKIP S3] {mid} ({s3['reason']}) | "
                f"H={hydrogen['fair_prob']:.3f} est={s3['ensemble_prob']:.3f} Mkt={spot:.3f}"
            )
            predictions[mid] = record
            continue

        # Stage 4 — gemini-4-hydrogen Devil's-Advocate double-check.
        if not can_call_budget(
            state, "hydrogen_usage", today_utc, h_calls_run,
            cfg["max_hydrogen_calls_per_run"], cfg["max_hydrogen_calls_per_day"]
        ):
            skipped_log.append({"question": question, "reason": "s4:hydrogen_budget_exhausted"})
            print(f"[SKIP S4] {mid} (hydrogen budget exhausted)")
            predictions[mid] = record
            continue

        time.sleep(cfg["api_delay_seconds"])
        h_calls_run += 1
        record_budget_call(state, "hydrogen_usage", today_utc)
        try:
            da_raw = call_gemini_json(
                cfg["gemini_api_key"],
                cfg["hydrogen_model"],
                build_devils_advocate_prompt(
                    question, desc, close_iso, headlines,
                    spot, hydrogen["fair_prob"],
                    flash["fair_prob"] if flash else None,
                    s3["ensemble_prob"],
                    hydrogen["evidence_quotes"], hydrogen["reasoning"],
                ),
                DEVILS_ADVOCATE_SCHEMA,
                timeout=45,
            )
            review = parse_devils_advocate_json(da_raw)
        except Exception as exc:
            if _is_rate_limit_error(exc):
                print("[WARN] Stage 4 hit HTTP 429; stopping gracefully.")
                api_429_stop = True
                predictions[mid] = record
                break
            skipped_log.append({"question": question, "reason": f"s4:error:{type(exc).__name__}"})
            predictions[mid] = record
            continue

        record["devils_advocate_ran"] = True
        record["still_valid"] = review["still_valid"]
        record["revised_fair_prob"] = review["revised_fair_prob"]
        record["counter_arguments"] = review["counter_arguments"]
        record["verdict_reason"] = review["verdict_reason"]

        decision = evaluate_stage4_trade_gate(
            review, pool_yes, pool_no, p_param, cfg["default_bet_mana"], cfg["min_edge"]
        )

        if decision["action"] == "trade":
            record["traded"] = True
            record["outcome"] = decision["outcome"]
            record["amount_mana"] = decision["amount_mana"]
            record["shares"] = decision["shares"]
            record["effective_price"] = decision["effective_price"]
            record["slippage"] = decision["slippage"]
            record["edge_after_slippage"] = decision["edge_after_slippage"]
            new_trades += 1

            if not cfg["dry_run"]:
                try:
                    bet_resp = place_live_bet(
                        cfg["manifold_api_base"],
                        cfg["manifold_api_key"],
                        mid,
                        decision["outcome"],
                        decision["amount_mana"],
                        timeout=cfg["http_timeout_seconds"],
                    )
                    record["live_bet_id"] = bet_resp.get("betId")
                    print(
                        f"[LIVE BET] {mid} {decision['outcome']} Ṁ{decision['amount_mana']:.2f} "
                        f"H={hydrogen['fair_prob']:.3f} Rev={review['revised_fair_prob']:.3f}"
                    )
                except Exception as exc:
                    record["traded"] = False
                    record["verdict_reason"] = f"live_bet_failed: {exc}"
                    new_trades -= 1
                    print(f"[ERROR] Live bet failed for {mid}: {exc}")
            else:
                print(
                    f"[PAPER TRADE] {mid} {decision['outcome']} Ṁ{decision['amount_mana']:.2f} "
                    f"H={hydrogen['fair_prob']:.3f} Rev={review['revised_fair_prob']:.3f} "
                    f"fill={decision['effective_price']:.3f} edge={decision['edge_after_slippage']:+.3f}"
                )
        else:
            skipped_log.append({"question": question, "reason": f"s4:{decision['reason']}"})
            print(
                f"[SKIP S4] {mid} ({decision['reason']}) | "
                f"H={hydrogen['fair_prob']:.3f} Rev={review['revised_fair_prob']:.3f} Mkt={spot:.3f}"
            )

        predictions[mid] = record

    state["runs"] = int(state.get("runs") or 0) + 1
    state["last_run_utc"] = now_iso
    state["last_run_skipped"] = skipped_log[:30]

    save_state(cfg["state_file"], state)
    Path(cfg["scoreboard_file"]).write_text(render_scoreboard_md(state, cfg), encoding="utf-8")

    print(
        f"[DONE] Triage={triage_calls} | H={h_calls_run} "
        f"(today {get_usage_today(state, 'hydrogen_usage', today_utc)}/{cfg['max_hydrogen_calls_per_day']}) | "
        f"F={f_calls_run} | NewTrades={new_trades} | TotalLogged={len(predictions)}"
    )
    return 0


# ---------------------------------------------------------------------------
# Offline Self-Tests (--self-test)
# ---------------------------------------------------------------------------

def run_self_tests() -> int:
    print("[SELF-TEST] Running offline pure-stdlib verification (Hydrogen-Only default + optional Ensemble)...")

    # 1) Default config verification.
    old_val = os.environ.pop("ENABLE_FLASH_ENSEMBLE", None)
    try:
        dcfg = load_config()
        assert dcfg["enable_flash_ensemble"] is False, "ENABLE_FLASH_ENSEMBLE must default to False"
        assert dcfg["dry_run"] is True
        assert dcfg["default_bet_mana"] == 3.0
        assert dcfg["min_liquidity"] == 100.0
        assert dcfg["min_edge"] == 0.12
    finally:
        if old_val is not None:
            os.environ["ENABLE_FLASH_ENSEMBLE"] = old_val

    # 2) Blind prompt anti-anchoring check.
    sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Google News</title>
      <item>
        <title>Fed signals steady path ahead of January meeting - Reuters</title>
        <link>https://example.com/1</link>
        <pubDate>Thu, 31 Dec 2026 12:00:00 GMT</pubDate>
        <source>Reuters</source>
      </item>
    </channel></rss>"""
    headlines = parse_rss_headlines(sample_rss, max_items=5)
    assert len(headlines) == 1 and headlines[0]["source"] == "Reuters"

    blind_p = build_blind_prompt(
        "Will the Federal Reserve cut rates in January 2027?",
        "Resolves YES if the FOMC cuts the target range at the Jan 2027 meeting.",
        "2027-01-27 19:00 UTC",
        headlines,
    )
    for forbidden in ("0.3714", "37.1%", "MANIFOLD CURRENT PROBABILITY", "BLIND HYDROGEN ESTIMATE"):
        assert forbidden.lower() not in blind_p.lower(), f"Leak found in blind prompt: {forbidden}"

    # 3) Strict payload stripping on BOTH Hydrogen and 3.8-Flash.
    forbidden_keys = ("temperature", "top_p", "topP", "top_k", "topK", "thinkingConfig", "thinking_budget", "thinkingLevel")
    for model in ("gemini-4-hydrogen", "gemini-3.8-flash"):
        gcfg = build_gemini_payload(model, blind_p, BLIND_ESTIMATE_SCHEMA)["generationConfig"]
        for fk in forbidden_keys:
            assert fk not in gcfg, f"Forbidden key {fk} present for {model}"

    # 4) Stage 3: Hydrogen-Only mode (flash=None) bypasses disagreement gate and uses Hydrogen directly.
    h_ok = {"fair_prob": 0.20, "confidence": "high", "evidence_quotes": ["Fed signals steady path"], "reasoning": "Hold."}
    s3_h_only = evaluate_stage3_gate(h_ok, None, 100.0, 100.0, 0.5, 3.0, 0.12, 0.15, 0.60)
    assert s3_h_only["passes"] and s3_h_only["disagreement"] is None
    assert abs(s3_h_only["ensemble_prob"] - 0.20) < 1e-6 and s3_h_only["outcome"] == "NO"

    # Optional Flash Ensemble mode still enforces disagreement gate and 60/40 blend.
    f_agree = {"fair_prob": 0.30, "confidence": "med", "evidence_quotes": ["Fed signals steady path"], "reasoning": "Hold."}
    f_disagree = {"fair_prob": 0.45, "confidence": "med", "evidence_quotes": ["Fed signals steady path"], "reasoning": "Cut?"}
    s3_dis = evaluate_stage3_gate(h_ok, f_disagree, 100.0, 100.0, 0.5, 3.0, 0.12, 0.15, 0.60)
    assert not s3_dis["passes"] and "model_disagreement" in s3_dis["reason"]
    s3_ens = evaluate_stage3_gate(h_ok, f_agree, 100.0, 100.0, 0.5, 99.0, 0.12, 0.15, 0.60)
    assert s3_ens["passes"] and abs(s3_ens["ensemble_prob"] - 0.24) < 1e-6 and s3_ens["amount_mana"] == 5.0

    # 5) CPMM slippage comparison (Ṁ3 vs Ṁ5 on thin pool).
    t3 = estimate_cpmm_trade(100.0, 100.0, 0.5, "YES", 3.0)
    t5 = estimate_cpmm_trade(100.0, 100.0, 0.5, "YES", 5.0)
    assert t3 is not None and t5 is not None and t3["slippage"] < t5["slippage"]

    # 6) Devil's-advocate & budget trackers.
    da_rej = parse_devils_advocate_json('{"still_valid": false, "revised_fair_prob": 0.48, "counter_arguments": ["trap"], "verdict_reason": "No edge."}')
    assert evaluate_stage4_trade_gate(da_rej, 100.0, 100.0, 0.5, 3.0, 0.12)["action"] == "skip"
    da_ok = parse_devils_advocate_json('{"still_valid": true, "revised_fair_prob": 0.25, "counter_arguments": ["minor"], "verdict_reason": "Still valid."}')
    assert evaluate_stage4_trade_gate(da_ok, 100.0, 100.0, 0.5, 3.0, 0.12)["action"] == "trade"

    st: dict[str, Any] = {"hydrogen_usage": {"date_utc": "2026-12-31", "calls": 14}}
    assert can_call_budget(st, "hydrogen_usage", "2026-12-31", 0, 5, 15)
    record_budget_call(st, "hydrogen_usage", "2026-12-31")
    assert not can_call_budget(st, "hydrogen_usage", "2026-12-31", 1, 5, 15)

    # 7) Resolution & Scoreboard ROI-first graduation gate.
    rec_no = {
        "market_id": "m1",
        "question": "Will Fed cut in Jan 2027?",
        "url": "https://manifold.markets/test/fed",
        "status": "open",
        "traded": True,
        "outcome": "NO",
        "amount_mana": 3.0,
        "shares": 5.8,
        "market_prob": 0.50,
        "hydrogen_prob": 0.20,
        "flash_prob": None,
        "ensemble_prob": 0.20,
        "revised_fair_prob": 0.25,
        "effective_price": 0.5172,
        "edge_after_slippage": 0.2328,
        "created_at_utc": "2026-12-31T00:00:00Z",
    }
    assert resolve_prediction_record(rec_no, {"isResolved": True, "resolution": "NO"}, "2027-01-28T00:00:00Z")
    assert abs(rec_no["brier_hydrogen"] - 0.04) < 1e-5
    assert rec_no["brier_flash"] is None
    assert abs(rec_no["brier_revised"] - 0.0625) < 1e-5
    assert abs(rec_no["pnl_mana"] - 2.8) < 1e-4

    md = render_scoreboard_md(
        {"runs": 1, "last_run_utc": "2027-01-28T00:00:00Z", "hydrogen_usage": {"date_utc": "2027-01-28", "calls": 2}, "predictions": {"m1": rec_no}, "last_run_skipped": []},
        load_config(),
    )
    assert "Primary Graduation Gate" in md
    assert "Realized Post-Slippage ROI%" in md
    assert "selection bias" in md.lower()

    print("[SELF-TEST] PASS — all 7 offline check groups succeeded.")
    return 0


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        return run_self_tests()
    return run_scanner(load_config())


if __name__ == "__main__":
    raise SystemExit(main())

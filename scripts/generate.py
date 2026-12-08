#!/usr/bin/env python3
"""Generate custom neon-aurora SVG cards for the GitHub Profile README."""

from __future__ import annotations

import datetime as dt
import html
import io
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageEnhance, ImageOps
except ImportError:
    Image = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "profile.config.json"
ASSETS_DIR = ROOT / "assets"

WIDTH = 850
FONT_SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Inter', Helvetica, Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'Cascadia Code', 'Fira Code', 'SFMono-Regular', Consolas, Menlo, monospace"

# (dot/accent, bar start, bar end, text percentage accent)
LANG_COLORS: dict[str, tuple[str, str, str, str]] = {
    "TypeScript": ("#3b82f6", "#2563eb", "#60a5fa", "#60a5fa"),
    "HTML": ("#f15a29", "#ea580c", "#f97316", "#f97316"),
    "CSS": ("#9333ea", "#7c3aed", "#c084fc", "#a855f7"),
    "JavaScript": ("#facc15", "#eab308", "#fde047", "#facc15"),
    "PLpgSQL": ("#60a5fa", "#38bdf8", "#93c5fd", "#7dd3fc"),
    "Python": ("#3b82f6", "#2563eb", "#38bdf8", "#60a5fa"),
    "Go": ("#06b6d4", "#0891b2", "#22d3ee", "#22d3ee"),
    "Rust": ("#fb923c", "#ea580c", "#fdba74", "#fb923c"),
    "Java": ("#f97316", "#c2410c", "#fb923c", "#fb923c"),
    "C#": ("#22c55e", "#16a34a", "#4ade80", "#4ade80"),
    "C++": ("#ec4899", "#db2777", "#f472b6", "#f472b6"),
    "Shell": ("#4ade80", "#16a34a", "#86efac", "#4ade80"),
    "Dockerfile": ("#38bdf8", "#0284c7", "#7dd3fc", "#38bdf8"),
    "Vue": ("#10b981", "#059669", "#34d399", "#34d399"),
    "Svelte": ("#ff3e00", "#ea580c", "#fb923c", "#fb923c"),
    "PHP": ("#818cf8", "#6366f1", "#a5b4fc", "#818cf8"),
}
FALLBACK_PALETTE = [
    ("#38bdf8", "#0284c7", "#7dd3fc", "#38bdf8"),
    ("#a855f7", "#7c3aed", "#c084fc", "#c084fc"),
    ("#10b981", "#059669", "#34d399", "#34d399"),
    ("#f43f5e", "#e11d48", "#fb7185", "#fb7185"),
]


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def lang_color(name: str, idx: int = 0) -> tuple[str, str, str, str]:
    return LANG_COLORS.get(name, FALLBACK_PALETTE[idx % len(FALLBACK_PALETTE)])


def http_get(url: str, accept: str | None = None) -> bytes:
    headers = {"User-Agent": "i8know-profile-readme-generator"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def http_get_json(url: str) -> Any:
    return json.loads(http_get(url, accept="application/vnd.github+json").decode("utf-8"))


def fetch_github_data(username: str) -> dict[str, Any]:
    user = http_get_json(f"https://api.github.com/users/{username}")
    repos_raw = http_get_json(
        f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated&type=owner"
    )

    lang_totals: dict[str, int] = {}
    repos: list[dict[str, Any]] = []
    total_stars = 0

    for repo in repos_raw:
        if repo.get("fork"):
            continue
        stars = int(repo.get("stargazers_count", 0))
        total_stars += stars
        repo_langs: dict[str, int] = {}
        try:
            repo_langs = http_get_json(repo["languages_url"])
        except Exception:
            if repo.get("language"):
                repo_langs = {repo["language"]: 1}
        for lname, bcount in repo_langs.items():
            lang_totals[lname] = lang_totals.get(lname, 0) + int(bcount)
        repos.append(
            {
                "name": repo["name"],
                "description": repo.get("description") or "",
                "language": repo.get("language") or (max(repo_langs, key=repo_langs.get) if repo_langs else "Code"),
                "stars": stars,
                "forks": int(repo.get("forks_count", 0)),
                "updated_at": repo.get("updated_at") or "",
                "pushed_at": repo.get("pushed_at") or repo.get("updated_at") or "",
                "html_url": repo.get("html_url") or f"https://github.com/{username}/{repo['name']}",
                "homepage": repo.get("homepage") or "",
                "languages": repo_langs,
            }
        )

    # Fetch contribution calendar (public HTML fragment)
    contrib_total = 0
    contrib_cells: list[tuple[str, int]] = []
    try:
        contrib_html = http_get(f"https://github.com/users/{username}/contributions").decode(
            "utf-8", errors="ignore"
        )
        m_total = re.search(r"([0-9,]+)\s+contributions?\s+in\s+the\s+last\s+year", contrib_html)
        if m_total:
            contrib_total = int(m_total.group(1).replace(",", ""))
        for m in re.finditer(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="([0-4])"', contrib_html):
            contrib_cells.append((m.group(1), int(m.group(2))))
        contrib_cells.sort(key=lambda item: item[0])
    except Exception as exc:
        print(f"Warning: could not fetch contribution calendar: {exc}", file=sys.stderr)

    avatar_bytes: bytes | None = None
    avatar_url = user.get("avatar_url")
    if avatar_url:
        sep = "&" if "?" in avatar_url else "?"
        try:
            avatar_bytes = http_get(f"{avatar_url}{sep}s=256")
        except Exception as exc:
            print(f"Warning: could not fetch avatar: {exc}", file=sys.stderr)

    return {
        "user": user,
        "repos": repos,
        "lang_totals": lang_totals,
        "total_stars": total_stars,
        "contrib_total": contrib_total,
        "contrib_cells": contrib_cells,
        "avatar_bytes": avatar_bytes,
    }


def avatar_to_ascii(avatar_bytes: bytes | None, cols: int = 58, rows: int = 32, invert: str = "auto", cutoff: int = 3) -> list[str]:
    if not avatar_bytes or Image is None:
        return [
            "                    .:++*####*++:.                    ",
            "                 :+*##############*+:                 ",
            "               .*####################*.               ",
            "              :########################:              ",
            "             .##########################.             ",
            "             *#####*+============+*#####*             ",
            "            :#####-                -#####:            ",
            "            *####+   .::      ::.   +####*            ",
            "            ####*    *##.    .##*    *####            ",
            "            ####+     ::      ::     +####            ",
            "            *####.        ..        .####*            ",
            "            :#####.   :+*####*+:   .#####:            ",
            "             *#####+:            :+#####*             ",
            "              +########################+              ",
            "                :+*################*+:                ",
        ]

    # Characters ordered from empty/sparse to dense/bright (matching terminal ASCII aesthetic)
    ramp = "  .,:;+*cS%#8"
    img = Image.open(io.BytesIO(avatar_bytes)).convert("L")
    img = ImageOps.autocontrast(img, cutoff=cutoff)
    img = ImageEnhance.Contrast(img).enhance(1.28)
    small = img.resize((cols, rows), Image.Resampling.LANCZOS)
    pixels = list(small.tobytes())
    mean_lum = sum(pixels) / max(len(pixels), 1)
    should_invert = (mean_lum > 130) if invert == "auto" else bool(invert)

    lines: list[str] = []
    n_ramp = len(ramp) - 1
    for r in range(rows):
        row_chars: list[str] = []
        for c in range(cols):
            val = pixels[r * cols + c]
            intensity = (255 - val) if should_invert else val
            norm = (intensity / 255.0) ** 1.28
            if norm < 0.14:
                row_chars.append(" ")
            else:
                scaled = (norm - 0.14) / 0.86
                idx = min(n_ramp, max(1, int(round(scaled * n_ramp))))
                row_chars.append(ramp[idx])
        lines.append("".join(row_chars))
    return lines


def relative_time(iso_ts: str) -> str:
    if not iso_ts:
        return "recently"
    try:
        parsed = dt.datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        now = dt.datetime.now(dt.timezone.utc)
        delta = max(dt.timedelta(0), now - parsed)
        secs = int(delta.total_seconds())
        if secs < 3600:
            mins = max(1, secs // 60)
            return f"{mins}m ago"
        if secs < 86400:
            return f"{secs // 3600}h ago"
        days = secs // 86400
        if days < 30:
            return f"{days}d ago"
        months = days // 30
        if months < 12:
            return f"{months}mo ago"
        return f"{days // 365}y ago"
    except Exception:
        return "recently"


def is_recently_active(iso_ts: str, within_days: int = 7) -> bool:
    if not iso_ts:
        return False
    try:
        parsed = dt.datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        now = dt.datetime.now(dt.timezone.utc)
        return (now - parsed).total_seconds() <= within_days * 86400
    except Exception:
        return False


def truncate(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def wrap_lines(text: str, max_chars: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    if not words:
        return ["No description provided."]
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines - 1:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and len(" ".join(words)) > len(" ".join(lines)):
        lines[-1] = truncate(lines[-1], max_chars)
    return lines


def aurora_shell(
    card_id: str,
    height: int,
    inner_svg: str,
    extra_defs: str = "",
    extra_css: str = "",
) -> str:
    """Wrap card content in the signature translucent dark-aurora glassmorphic frame."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img">
  <defs>
    <clipPath id="clip-{card_id}">
      <rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="18"/>
    </clipPath>
    <clipPath id="inner-clip-{card_id}">
      <rect x="16" y="16" width="{WIDTH - 32}" height="{height - 32}" rx="14"/>
    </clipPath>

    <!-- Aurora mesh ambient glows -->
    <radialGradient id="g-blue-{card_id}" cx="19%" cy="4%" r="48%" fx="19%" fy="4%">
      <stop offset="0%" stop-color="#2563eb" stop-opacity="0.48"/>
      <stop offset="45%" stop-color="#1d4ed8" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#080c15" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="g-emerald-{card_id}" cx="70%" cy="16%" r="44%" fx="70%" fy="16%">
      <stop offset="0%" stop-color="#10b981" stop-opacity="0.34"/>
      <stop offset="48%" stop-color="#059669" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#080c15" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="g-violet-{card_id}" cx="62%" cy="100%" r="46%" fx="62%" fy="100%">
      <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.40"/>
      <stop offset="50%" stop-color="#6d28d9" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#080c15" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="g-cyan-{card_id}" cx="95%" cy="85%" r="36%" fx="95%" fy="85%">
      <stop offset="0%" stop-color="#0ea5e9" stop-opacity="0.26"/>
      <stop offset="100%" stop-color="#080c15" stop-opacity="0"/>
    </radialGradient>

    <!-- Frame border gradients -->
    <linearGradient id="outer-stroke-{card_id}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#60a5fa" stop-opacity="0.52"/>
      <stop offset="45%" stop-color="#334155" stop-opacity="0.32"/>
      <stop offset="75%" stop-color="#8b5cf6" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.48"/>
    </linearGradient>
    <linearGradient id="inner-stroke-{card_id}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#93c5fd" stop-opacity="0.28"/>
      <stop offset="50%" stop-color="#475569" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#c4b5fd" stop-opacity="0.26"/>
    </linearGradient>
    <linearGradient id="top-sheen-{card_id}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="25%" stop-color="#93c5fd" stop-opacity="0.18"/>
      <stop offset="70%" stop-color="#6ee7b7" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    {extra_defs}
  </defs>

  <style>
    .sans {{ font-family: {FONT_SANS}; }}
    .mono {{ font-family: {FONT_MONO}; }}
    @keyframes blink {{
      0%, 58% {{ opacity: 1; }}
      59%, 100% {{ opacity: 0; }}
    }}
    .cursor {{ animation: blink 1.05s steps(1, end) infinite; }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.45; }}
    }}
    .pulse {{ animation: pulseDot 2.2s ease-in-out infinite; }}
    {extra_css}
  </style>

  <!-- Outer aurora glass frame -->
  <g clip-path="url(#clip-{card_id})">
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="#080c15"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#g-blue-{card_id})"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#g-emerald-{card_id})"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#g-violet-{card_id})"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#g-cyan-{card_id})"/>
  </g>
  <rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="18" fill="none" stroke="url(#outer-stroke-{card_id})" stroke-width="1.2"/>

  <!-- Inner recessed dark glass surface -->
  <rect x="16" y="16" width="{WIDTH - 32}" height="{height - 32}" rx="14" fill="#070b13" fill-opacity="0.72" stroke="url(#inner-stroke-{card_id})" stroke-width="1"/>
  <line x1="36" y1="16.5" x2="{WIDTH - 36}" y2="16.5" stroke="url(#top-sheen-{card_id})" stroke-width="1"/>

  {inner_svg}
</svg>
"""


def build_hero_terminal(cfg: dict[str, Any], data: dict[str, Any], top_langs: list[tuple[str, float]]) -> str:
    height = 428
    username = cfg["username"]
    host = cfg.get("terminalHost", "devos")
    display_name = cfg.get("displayName") or data["user"].get("name") or username
    role = cfg.get("role") or "Software Developer"
    location = cfg.get("location") or data["user"].get("location") or "the public internet"
    stack_str = ", ".join(name for name, _ in top_langs) or "TypeScript, HTML, CSS"

    public_repos = int(data["user"].get("public_repos", len(data["repos"])))
    total_stars = data["total_stars"]
    contrib_total = data["contrib_total"]

    ascii_cfg = cfg.get("ascii", {})
    ascii_lines = avatar_to_ascii(
        data["avatar_bytes"],
        cols=int(ascii_cfg.get("cols", 58)),
        rows=int(ascii_cfg.get("rows", 32)),
        invert=ascii_cfg.get("invert", "auto"),
        cutoff=int(ascii_cfg.get("contrastCutoff", 3)),
    )

    # Render ASCII rows symmetrically centered inside left panel (x=18..386, width=368)
    ascii_svg_lines: list[str] = []
    start_y = 78
    line_step = 9.9
    ascii_cols = max((len(l) for l in ascii_lines), default=58)
    est_w = ascii_cols * 5.22
    ascii_x = max(26.0, 18.0 + (368.0 - est_w) / 2.0)
    for i, line in enumerate(ascii_lines):
        if line.strip():
            y = start_y + i * line_step
            ascii_svg_lines.append(
                f'    <text x="{ascii_x:.1f}" y="{y:.1f}" class="mono" font-size="8.7" fill="#88c0f8" xml:space="preserve">{esc(line)}</text>'
            )

    # Wrap stack nicely if > 42 chars
    stack_lines = wrap_lines(stack_str, 42, 2)
    stack_svg = []
    for idx, sl in enumerate(stack_lines):
        sy = 204 + idx * 17
        stack_svg.append(
            f'    <text x="506" y="{sy}" class="mono" font-size="11.4" fill="#f1f5f9">{esc(sl)}</text>'
        )

    signal_base_y = 256 if len(stack_lines) == 1 else 264

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img">
  <defs>
    <clipPath id="hero-clip">
      <rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="16"/>
    </clipPath>
    <linearGradient id="hero-border" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.72"/>
      <stop offset="35%" stop-color="#1e40af" stop-opacity="0.45"/>
      <stop offset="70%" stop-color="#10b981" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.68"/>
    </linearGradient>
    <radialGradient id="hero-glow-top" cx="50%" cy="0%" r="60%">
      <stop offset="0%" stop-color="#0ea5e9" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#050a14" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="hero-glow-br" cx="90%" cy="100%" r="45%">
      <stop offset="0%" stop-color="#10b981" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#050a14" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="panel-stroke" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.32"/>
      <stop offset="50%" stop-color="#1e3a5f" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#34d399" stop-opacity="0.28"/>
    </linearGradient>
  </defs>

  <style>
    .mono {{ font-family: {FONT_MONO}; }}
    @keyframes livePulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    .live-dot {{ animation: livePulse 2s ease-in-out infinite; }}
  </style>

  <!-- Terminal window shell -->
  <g clip-path="url(#hero-clip)">
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="#050a14"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#hero-glow-top)"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#hero-glow-br)"/>

    <!-- Titlebar -->
    <rect x="0" y="0" width="{WIDTH}" height="38" fill="#080f1d" fill-opacity="0.88"/>
    <line x1="0" y1="38" x2="{WIDTH}" y2="38" stroke="#1e293b" stroke-width="1"/>
  </g>
  <rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="16" fill="none" stroke="url(#hero-border)" stroke-width="1.2"/>

  <!-- macOS Traffic Lights -->
  <circle cx="22" cy="19" r="4.8" fill="#ff5f56"/>
  <circle cx="38" cy="19" r="4.8" fill="#ffbd2e"/>
  <circle cx="54" cy="19" r="4.8" fill="#27c93f"/>

  <!-- Center terminal prompt -->
  <text x="{WIDTH // 2}" y="23" text-anchor="middle" class="mono" font-size="11.2" fill="#64748b">{esc(username)}@{esc(host)} ~ $ ./profile.sh --live</text>

  <!-- LIVE indicator -->
  <circle cx="792" cy="19" r="6" fill="#38bdf8" fill-opacity="0.18" class="live-dot"/>
  <circle cx="792" cy="19" r="3.2" fill="#38bdf8" class="live-dot"/>
  <text x="802" y="23" class="mono" font-size="10.5" font-weight="600" letter-spacing="1.2" fill="#94a3b8">LIVE</text>

  <!-- Section captions -->
  <text x="24" y="54" class="mono" font-size="9.8" letter-spacing="1.2" fill="#64748b">VISUAL.MAP</text>
  <text x="406" y="54" class="mono" font-size="9.8" letter-spacing="1.2" fill="#64748b">SYSTEM.INFO</text>

  <!-- Left Panel: VISUAL.MAP -->
  <rect x="18" y="60" width="368" height="348" rx="10" fill="#070d18" stroke="url(#panel-stroke)" stroke-width="1"/>
  <g>
{chr(10).join(ascii_svg_lines)}
  </g>

  <!-- Right Panel: SYSTEM.INFO -->
  <rect x="400" y="60" width="432" height="348" rx="10" fill="#070d18" stroke="url(#panel-stroke)" stroke-width="1"/>

  <!-- IDENTITY -->
  <text x="424" y="92" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#34d399">IDENTITY</text>

  <text x="424" y="123" class="mono" font-size="11.4" fill="#38bdf8">Name</text>
  <text x="506" y="123" class="mono" font-size="11.4" fill="#f1f5f9">{esc(display_name)}</text>

  <text x="424" y="150" class="mono" font-size="11.4" fill="#38bdf8">Role</text>
  <text x="506" y="150" class="mono" font-size="11.4" fill="#f1f5f9">{esc(role)}</text>

  <text x="424" y="177" class="mono" font-size="11.4" fill="#38bdf8">Location</text>
  <text x="506" y="177" class="mono" font-size="11.4" fill="#f1f5f9">{esc(location)}</text>

  <text x="424" y="204" class="mono" font-size="11.4" fill="#38bdf8">Stack</text>
{chr(10).join(stack_svg)}

  <!-- Subtle separator -->
  <line x1="424" y1="{signal_base_y - 24}" x2="808" y2="{signal_base_y - 24}" stroke="#1e293b" stroke-opacity="0.7" stroke-width="1"/>

  <!-- PUBLIC SIGNAL -->
  <text x="424" y="{signal_base_y}" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#34d399">PUBLIC SIGNAL</text>

  <text x="424" y="{signal_base_y + 30}" class="mono" font-size="11.4" fill="#38bdf8">Repos</text>
  <text x="506" y="{signal_base_y + 30}" class="mono" font-size="11.4" fill="#f1f5f9">{public_repos}</text>

  <text x="424" y="{signal_base_y + 57}" class="mono" font-size="11.4" fill="#38bdf8">Stars</text>
  <text x="506" y="{signal_base_y + 57}" class="mono" font-size="11.4" fill="#f1f5f9">{total_stars}</text>

  <text x="424" y="{signal_base_y + 84}" class="mono" font-size="11.4" fill="#38bdf8">Activity</text>
  <text x="506" y="{signal_base_y + 84}" class="mono" font-size="11.4" fill="#f1f5f9">{contrib_total}</text>

  <text x="424" y="{signal_base_y + 111}" class="mono" font-size="11.4" fill="#38bdf8">GitHub</text>
  <text x="506" y="{signal_base_y + 111}" class="mono" font-size="11.4" fill="#f1f5f9">@{esc(username)}</text>
</svg>
"""


def build_about_card(cfg: dict[str, Any]) -> str:
    height = 198
    eyebrow = cfg.get("aboutEyebrow", "ABOUT")
    headlines = cfg.get("aboutHeadline") or [
        "Engineer building with TypeScript and shipping",
        "open source.",
    ]
    status = cfg.get("aboutStatus", "open to collaboration")

    headline_svg = []
    for i, line in enumerate(headlines[:2]):
        y = 96 + i * 33
        headline_svg.append(
            f'  <text x="42" y="{y}" class="sans" font-size="25.5" font-weight="800" letter-spacing="-0.4" fill="#f8fafc">{esc(line)}</text>'
        )

    status_y = 160 if len(headlines) >= 2 else 134

    inner = f"""  <!-- Subtle decorative geometric rings on right -->
  <g clip-path="url(#inner-clip-about)">
    <circle cx="736" cy="99" r="30" fill="none" stroke="#ffffff" stroke-opacity="0.05" stroke-width="1"/>
    <circle cx="736" cy="99" r="56" fill="none" stroke="#93c5fd" stroke-opacity="0.04" stroke-width="1"/>
    <circle cx="736" cy="99" r="84" fill="none" stroke="#34d399" stroke-opacity="0.03" stroke-width="1"/>
  </g>

  <text x="42" y="56" class="sans" font-size="11" font-weight="700" letter-spacing="3.5" fill="#94a3b8">{esc(eyebrow)}</text>
{chr(10).join(headline_svg)}
  <text x="42" y="{status_y}" class="mono" font-size="12.8" font-weight="600" fill="#60a5fa">&gt; {esc(status)} <tspan class="cursor" fill="#38bdf8">_</tspan></text>"""

    return aurora_shell("about", height, inner)


def build_language_stack(top_langs: list[tuple[str, float]]) -> str:
    if not top_langs:
        top_langs = [("TypeScript", 100.0)]

    row_start_y = 122
    row_step = 30
    height = max(220, row_start_y + len(top_langs) * row_step + 26)

    extra_defs: list[str] = []
    rows_svg: list[str] = []

    bar_x = 304
    bar_max_w = 504

    for idx, (lname, pct) in enumerate(top_langs):
        y = row_start_y + idx * row_step
        dot_c, start_c, end_c, txt_c = lang_color(lname, idx)
        grad_id = f"lang-grad-{idx}"
        extra_defs.append(
            f"""    <linearGradient id="{grad_id}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{start_c}"/>
      <stop offset="100%" stop-color="{end_c}"/>
    </linearGradient>"""
        )

        pct_display = max(1, int(round(pct))) if pct >= 0.5 else 1
        bar_w = max(14, round(bar_max_w * min(100.0, pct) / 100.0, 1))
        delay = f"{idx * 0.10:.2f}s"

        rows_svg.append(
            f"""  <g>
    <circle cx="48" cy="{y - 4.5}" r="4.5" fill="{dot_c}"/>
    <text x="64" y="{y}" class="sans" font-size="13.5" font-weight="700" fill="#f8fafc">{esc(lname)}</text>
    <text x="280" y="{y}" text-anchor="end" class="sans" font-size="13" font-weight="700" fill="{txt_c}">{pct_display}%</text>
    <rect x="{bar_x}" y="{y - 10}" width="{bar_max_w}" height="10" rx="5" fill="#1e293b" fill-opacity="0.72"/>
    <rect x="{bar_x}" y="{y - 10}" width="{bar_w}" height="10" rx="5" fill="url(#{grad_id})" class="bar-anim" style="animation-delay: {delay};"/>
  </g>"""
        )

    extra_css = f"""
    @keyframes barGrow {{
      from {{ transform: scaleX(0); }}
      to {{ transform: scaleX(1); }}
    }}
    .bar-anim {{
      transform-box: view-box;
      transform-origin: {bar_x}px 0px;
      animation: barGrow 0.9s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}"""

    inner = f"""  <text x="42" y="62" class="sans" font-size="23" font-weight="800" letter-spacing="-0.4" fill="#f8fafc">Language Stack</text>
  <text x="42" y="83" class="sans" font-size="12.5" fill="#94a3b8">Repository-weighted technologies</text>
  <text x="808" y="62" text-anchor="end" class="mono" font-size="12.5" font-weight="600" fill="#38bdf8">&gt; stack.scan <tspan class="cursor">_</tspan></text>

{chr(10).join(rows_svg)}"""

    return aurora_shell("langs", height, inner, extra_defs="\n".join(extra_defs), extra_css=extra_css)


def build_profile_signal(data: dict[str, Any]) -> str:
    height = 236
    stars = data["total_stars"]
    contribs = data["contrib_total"]
    repos = int(data["user"].get("public_repos", len(data["repos"])))
    followers = int(data["user"].get("followers", 0))

    def bar_ratio(val: int, ref: int) -> float:
        if val <= 0:
            return 0.06
        return min(1.0, max(0.08, math.log1p(val) / math.log1p(ref)))

    metrics = [
        ("Stars", stars, "#60a5fa", "#3b82f6", "#60a5fa", bar_ratio(stars, 100)),
        ("Contributions", contribs, "#22d3ee", "#06b6d4", "#22d3ee", bar_ratio(contribs, 400)),
        ("Repos", repos, "#a855f7", "#9333ea", "#c084fc", bar_ratio(repos, 80)),
        ("Followers", followers, "#4ade80", "#16a34a", "#4ade80", bar_ratio(followers, 100)),
    ]

    card_w = 180
    card_h = 104
    gap = 16
    start_x = 41
    y0 = 102

    extra_defs: list[str] = []
    cards_svg: list[str] = []

    for idx, (label, value, color, g1, g2, ratio) in enumerate(metrics):
        x = start_x + idx * (card_w + gap)
        bar_w = round(144 * ratio, 1)
        gid = f"sig-bar-{idx}"
        extra_defs.append(
            f"""    <linearGradient id="{gid}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{g1}"/>
      <stop offset="100%" stop-color="{g2}"/>
    </linearGradient>"""
        )
        cards_svg.append(
            f"""  <g>
    <rect x="{x}" y="{y0}" width="{card_w}" height="{card_h}" rx="12" fill="#080d17" fill-opacity="0.86" stroke="#334155" stroke-opacity="0.72" stroke-width="1"/>
    <text x="{x + 18}" y="{y0 + 27}" class="sans" font-size="12" font-weight="500" fill="#94a3b8">{label}</text>
    <text x="{x + 18}" y="{y0 + 69}" class="sans" font-size="33" font-weight="800" letter-spacing="-1" fill="{color}">{value:,}</text>
    <rect x="{x + 18}" y="{y0 + 83}" width="144" height="5.5" rx="2.75" fill="#1e293b" fill-opacity="0.8"/>
    <rect x="{x + 18}" y="{y0 + 83}" width="{bar_w}" height="5.5" rx="2.75" fill="url(#{gid})"/>
  </g>"""
        )

    inner = f"""  <text x="42" y="62" class="sans" font-size="23" font-weight="800" letter-spacing="-0.4" fill="#f8fafc">Profile Signal</text>
  <text x="42" y="83" class="sans" font-size="12.5" fill="#94a3b8">Live GitHub stats · auto-synced daily</text>
  <circle cx="798" cy="58" r="6" fill="#3b82f6" fill-opacity="0.22" class="pulse"/>
  <circle cx="798" cy="58" r="3.5" fill="#3b82f6" class="pulse"/>

{chr(10).join(cards_svg)}"""

    return aurora_shell("signal", height, inner, extra_defs="\n".join(extra_defs))


def build_projects_card(cfg: dict[str, Any], data: dict[str, Any]) -> str:
    repos_by_name = {r["name"].lower(): r for r in data["repos"]}
    featured_names: list[str] = cfg.get("featuredRepos") or []

    selected: list[dict[str, Any]] = []
    for name in featured_names:
        repo = repos_by_name.get(name.lower())
        if repo:
            selected.append(repo)

    if not selected:
        selected = sorted(
            data["repos"],
            key=lambda r: (r["stars"], r["pushed_at"]),
            reverse=True,
        )[:2]

    cols = 2
    rows_count = max(1, math.ceil(len(selected) / cols))
    card_w = 376
    card_h = 158
    gap_x = 18
    gap_y = 16
    start_x = 40
    start_y = 84
    height = start_y + rows_count * card_h + (rows_count - 1) * gap_y + 34

    cards_svg: list[str] = []
    donut_r = 25
    circumference = 2 * math.pi * donut_r

    for idx, repo in enumerate(selected):
        col = idx % cols
        row = idx // cols
        x = start_x + col * (card_w + gap_x)
        y = start_y + row * (card_h + gap_y)

        # If odd last card in a 2-col layout, center it nicely
        if len(selected) % 2 == 1 and idx == len(selected) - 1:
            x = (WIDTH - card_w) // 2

        pushed = repo.get("pushed_at") or repo.get("updated_at") or ""
        active = is_recently_active(pushed, within_days=7)
        status_color = "#22c55e" if active else "#64748b"
        status_glow = f'<circle cx="{x + card_w - 18}" cy="{y + 15}" r="6" fill="#22c55e" fill-opacity="0.22"/>' if active else ""

        desc_lines = wrap_lines(repo.get("description") or "No description provided.", 33, 2)
        desc_svg = []
        for d_i, dl in enumerate(desc_lines):
            desc_svg.append(
                f'    <text x="{x + 18}" y="{y + 80 + d_i * 15}" class="sans" font-size="11.4" fill="#94a3b8">{esc(dl)}</text>'
            )

        primary_lang = repo.get("language") or "Code"
        pill_w = max(68, len(primary_lang) * 7 + 22)
        p_dot, _, _, p_txt = lang_color(primary_lang, idx)

        # Build multi-segment language donut
        rlangs: dict[str, int] = repo.get("languages") or {}
        total_b = sum(rlangs.values())
        cx = x + card_w - 58
        cy = y + 95
        donut_arcs: list[str] = [
            f'    <circle cx="{cx}" cy="{cy}" r="{donut_r}" fill="none" stroke="#1e293b" stroke-width="6.5"/>'
        ]
        top_pct = 100
        if total_b > 0:
            sorted_rl = sorted(rlangs.items(), key=lambda kv: kv[1], reverse=True)
            top_pct = max(1, int(round(sorted_rl[0][1] * 100.0 / total_b)))
            offset = 0.0
            for l_idx, (lname, bcount) in enumerate(sorted_rl[:5]):
                frac = bcount / total_b
                seg = frac * circumference
                seg_color = lang_color(lname, l_idx)[0]
                donut_arcs.append(
                    f'    <circle cx="{cx}" cy="{cy}" r="{donut_r}" fill="none" stroke="{seg_color}" stroke-width="6.5" '
                    f'stroke-dasharray="{seg:.2f} {circumference:.2f}" stroke-dashoffset="{-offset:.2f}" '
                    f'transform="rotate(-90 {cx} {cy})"/>'
                )
                offset += seg
        else:
            donut_arcs.append(
                f'    <circle cx="{cx}" cy="{cy}" r="{donut_r}" fill="none" stroke="{p_dot}" stroke-width="6.5"/>'
            )

        rel_updated = relative_time(pushed)

        cards_svg.append(
            f"""  <g>
    <rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="12" fill="#090f1c" fill-opacity="0.88" stroke="#334155" stroke-opacity="0.72" stroke-width="1"/>
    <!-- Mini terminal bar -->
    <circle cx="{x + 16}" cy="{y + 15}" r="2.2" fill="#60a5fa"/>
    <text x="{x + 25}" y="{y + 19}" class="mono" font-size="10.8" fill="#94a3b8">{esc(repo["name"])}</text>
    {status_glow}
    <circle cx="{x + card_w - 18}" cy="{y + 15}" r="3.6" fill="{status_color}"/>
    <line x1="{x + 1}" y1="{y + 30}" x2="{x + card_w - 1}" y2="{y + 30}" stroke="#1e293b" stroke-width="1"/>

    <!-- Repo title & accent underscore -->
    <text x="{x + 18}" y="{y + 59}" class="sans" font-size="16" font-weight="800" fill="#f8fafc">{esc(repo["name"])}<tspan class="mono" font-size="14" font-weight="600" fill="#3b82f6"> _</tspan></text>

    <!-- Description -->
{chr(10).join(desc_svg)}

    <!-- Language pill -->
    <rect x="{x + 18}" y="{y + 105}" width="{pill_w}" height="21" rx="10.5" fill="{p_dot}" fill-opacity="0.16" stroke="{p_dot}" stroke-opacity="0.48" stroke-width="1"/>
    <text x="{x + 18 + pill_w / 2:.1f}" y="{y + 119}" text-anchor="middle" class="sans" font-size="10.8" font-weight="600" fill="{p_txt}">{esc(primary_lang)}</text>

    <!-- Footer stats -->
    <text x="{x + 18}" y="{y + 144}" class="mono" font-size="10.8" fill="#60a5fa">&#9733; <tspan fill="#e2e8f0" font-weight="600">{repo["stars"]}</tspan><tspan fill="#64748b">  updated {esc(rel_updated)}</tspan></text>

    <!-- Multi-segment language donut -->
{chr(10).join(donut_arcs)}
    <text x="{cx}" y="{cy + 4}" text-anchor="middle" class="sans" font-size="11.5" font-weight="800" fill="#f8fafc">{top_pct}%</text>
  </g>"""
        )

    count_label = f"{len(selected)} project" if len(selected) == 1 else f"{len(selected)} projects"
    inner = f"""  <text x="40" y="51" class="mono" font-size="12" font-weight="700" letter-spacing="2" fill="#60a5fa">PROJECTS.LIST</text>
  <text x="190" y="51" class="mono" font-size="11.4" fill="#64748b">./projects.sh --all</text>
  <text x="810" y="51" text-anchor="end" class="mono" font-size="11.4" fill="#64748b">{count_label}</text>
  <line x1="40" y1="66" x2="810" y2="66" stroke="#334155" stroke-opacity="0.6" stroke-width="1"/>

{chr(10).join(cards_svg)}"""

    return aurora_shell("projects", height, inner)


def build_space_shooter(data: dict[str, Any]) -> str:
    """Build animated SVG contribution-graph Space Shooter matching the dark arcade aesthetic."""
    height = 266
    cols = 52
    rows = 7
    cell_size = 11
    pitch = 14
    grid_w = cols * pitch - (pitch - cell_size)  # 725
    x0 = (WIDTH - grid_w) // 2  # 62
    y0 = 28

    # Map real contribution dates into a 52x7 matrix (Sun=0 .. Sat=6)
    grid: list[list[int]] = [[0 for _ in range(cols)] for _ in range(rows)]
    cells: list[tuple[str, int]] = data.get("contrib_cells") or []

    if cells:
        last_date = dt.date.fromisoformat(cells[-1][0])
        # Sunday of the last week column
        days_since_sun = (last_date.weekday() + 1) % 7
        last_sunday = last_date - dt.timedelta(days=days_since_sun)
        first_sunday = last_sunday - dt.timedelta(weeks=cols - 1)
        for date_str, level in cells:
            d = dt.date.fromisoformat(date_str)
            diff = (d - first_sunday).days
            if 0 <= diff < cols * 7:
                c = diff // 7
                r = diff % 7
                grid[r][c] = level
    else:
        # Fallback active pattern on the right columns if offline
        for c in range(44, 51):
            for r in range(7):
                if (c + r) % 2 == 0:
                    grid[r][c] = ((c * r) % 4) + 1

    # Pick up to 8 real active target cells (bottom-most per active column first, like real arcade shooter)
    targets: list[tuple[int, int, int]] = []  # (col, row, level)
    for c in range(cols):
        for r in range(rows - 1, -1, -1):
            if grid[r][c] > 0:
                targets.append((c, r, grid[r][c]))

    # Choose up to 8 well-spaced targets across active cells
    if len(targets) > 8:
        step = len(targets) / 8.0
        chosen_targets = [targets[int(i * step)] for i in range(8)]
    else:
        chosen_targets = targets[:]

    # If user has zero contributions, pick a gentle demo patrol target
    if not chosen_targets:
        chosen_targets = [(25, 6, 3), (32, 5, 2), (40, 6, 4), (46, 4, 3)]

    target_index_map = {(c, r): idx for idx, (c, r, _) in enumerate(chosen_targets)}
    n_targets = len(chosen_targets)
    loop_dur = max(8.0, n_targets * 1.45)

    # Ship baseline coordinates (well above the bottom HUD bar so they never overlap)
    ship_y = 188
    ship_home_x = x0 + chosen_targets[0][0] * pitch + cell_size / 2

    # Build CSS keyframes for ship movement, lasers, impact rings, and cell destruction
    css_parts: list[str] = []

    # 1) Ship horizontal patrol keyframes (ship drawn centered at x=0, y=ship_y, translated via translateX)
    ship_kf: list[str] = []
    for i, (tc, tr, _) in enumerate(chosen_targets):
        tx = x0 + tc * pitch + cell_size / 2
        slot_start = (i / n_targets) * 100.0
        arrive_pct = slot_start + (0.38 / n_targets) * 100.0
        leave_pct = slot_start + (0.86 / n_targets) * 100.0
        if i == 0:
            ship_kf.append(f"0% {{ transform: translateX({tx:.1f}px); }}")
        ship_kf.append(f"{arrive_pct:.2f}% {{ transform: translateX({tx:.1f}px); }}")
        ship_kf.append(f"{leave_pct:.2f}% {{ transform: translateX({tx:.1f}px); }}")
    ship_kf.append(f"100% {{ transform: translateX({ship_home_x:.1f}px); }}")
    css_parts.append("@keyframes shipPatrol {\n  " + "\n  ".join(ship_kf) + "\n}")
    css_parts.append(f".ship {{ animation: shipPatrol {loop_dur:.2f}s ease-in-out infinite; }}")

    css_parts.append("""@keyframes flameFlicker {
  0%, 100% { transform: scaleY(1); opacity: 0.95; }
  50% { transform: scaleY(0.72); opacity: 0.7; }
}
.flame { transform-box: fill-box; transform-origin: center top; animation: flameFlicker 0.16s ease-in-out infinite; }
@keyframes starTwinkle {
  0%, 100% { opacity: 0.25; }
  50% { opacity: 0.75; }
}
.star-a { animation: starTwinkle 3.2s ease-in-out infinite; }
.star-b { animation: starTwinkle 4.4s ease-in-out 1.1s infinite; }""")

    lasers_svg: list[str] = []
    rings_svg: list[str] = []

    for i, (tc, tr, _) in enumerate(chosen_targets):
        tx = x0 + tc * pitch + cell_size / 2
        ty = y0 + tr * pitch + cell_size / 2
        slot = 100.0 / n_targets
        fire_p = i * slot + 0.40 * slot
        hit_p = i * slot + 0.62 * slot
        ring_end_p = min(98.5, i * slot + 0.95 * slot)

        # Laser bolt keyframes (shoots from ship nose y=182 up to ty)
        travel_dy = ty - (ship_y - 20)
        css_parts.append(
            f"""@keyframes laser-{i} {{
  0%, {max(0, fire_p - 0.5):.2f}% {{ opacity: 0; transform: translateY(0px); }}
  {fire_p:.2f}% {{ opacity: 1; transform: translateY(0px); }}
  {hit_p:.2f}% {{ opacity: 1; transform: translateY({travel_dy:.1f}px); }}
  {min(99.5, hit_p + 1.2):.2f}%, 100% {{ opacity: 0; transform: translateY({travel_dy:.1f}px); }}
}}
.laser-{i} {{ animation: laser-{i} {loop_dur:.2f}s linear infinite; }}"""
        )

        # Glowing green impact ring keyframes
        css_parts.append(
            f"""@keyframes ring-{i} {{
  0%, {max(0, hit_p - 0.3):.2f}% {{ opacity: 0; transform: scale(0.35); }}
  {hit_p:.2f}% {{ opacity: 1; transform: scale(0.75); }}
  {ring_end_p:.2f}% {{ opacity: 0; transform: scale(1.65); }}
  100% {{ opacity: 0; transform: scale(1.65); }}
}}
.ring-{i} {{ transform-box: fill-box; transform-origin: center; animation: ring-{i} {loop_dur:.2f}s ease-out infinite; }}"""
        )

        # Target cell flash & clear until wave reset
        css_parts.append(
            f"""@keyframes cellHit-{i} {{
  0%, {max(0, hit_p - 0.2):.2f}% {{ opacity: 1; }}
  {hit_p:.2f}% {{ opacity: 0.22; }}
  94% {{ opacity: 0.14; }}
  98%, 100% {{ opacity: 1; }}
}}
.cell-hit-{i} {{ animation: cellHit-{i} {loop_dur:.2f}s linear infinite; }}"""
        )

        lasers_svg.append(
            f'  <rect x="{tx - 1.4:.1f}" y="{ship_y - 28}" width="2.8" height="12" rx="1.4" fill="#4ade80" filter="url(#glow-green)" class="laser-{i}"/>'
        )
        rings_svg.append(
            f'  <circle cx="{tx:.1f}" cy="{ty:.1f}" r="11" fill="none" stroke="#4ade80" stroke-width="2.4" filter="url(#glow-green)" class="ring-{i}"/>'
        )

    # Render 52x7 contribution cells
    level_fills = {
        0: "#161c27",
        1: "#0e4429",
        2: "#006d32",
        3: "#26a641",
        4: "#39d353",
    }

    cells_svg: list[str] = []
    for c in range(cols):
        for r in range(rows):
            lvl = grid[r][c]
            cx = x0 + c * pitch
            cy = y0 + r * pitch
            fill = level_fills.get(lvl, "#161c27")
            if lvl == 0:
                cells_svg.append(
                    f'    <rect x="{cx}" y="{cy}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="{fill}"/>'
                )
            else:
                t_idx = target_index_map.get((c, r))
                cls_attr = f' class="cell-hit-{t_idx}"' if t_idx is not None else ""
                glow_attr = ' filter="url(#glow-soft)"' if lvl >= 3 else ""
                # Base empty cell underneath so cleared cells cleanly show empty dark slot
                cells_svg.append(
                    f'    <rect x="{cx}" y="{cy}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="#161c27"/>'
                )
                dot_svg = ""
                if lvl >= 2:
                    dot_svg = f'<circle cx="{cx + cell_size / 2:.1f}" cy="{cy + cell_size / 2:.1f}" r="1.2" fill="#bbf7d0" fill-opacity="0.85"/>'
                cells_svg.append(
                    f'    <g{cls_attr}><rect x="{cx}" y="{cy}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="{fill}"{glow_attr}/>{dot_svg}</g>'
                )

    # Floating iconic lock-on orb near center-left (echoes Image 3's signature glowing reticle)
    orb_x = 425
    orb_y = 152

    # Ambient edge stars
    stars = [
        (36, 46, 1.1, "star-a"),
        (32, 118, 1.2, "star-b"),
        (38, 188, 1.0, "star-a"),
        (58, 242, 1.1, "star-b"),
        (812, 54, 1.1, "star-b"),
        (816, 134, 1.2, "star-a"),
        (806, 212, 1.0, "star-b"),
        (788, 244, 1.1, "star-a"),
    ]
    stars_svg = [
        f'  <circle cx="{sx}" cy="{sy}" r="{sr}" fill="#94a3b8" class="{sc}"/>'
        for sx, sy, sr, sc in stars
    ]

    # Bottom-right 4 green HUD indicator dots (cleanly below ship flight lane)
    hud_dots = [
        f'  <circle cx="{702 + i * 22}" cy="240" r="3.5" fill="#4ade80" filter="url(#glow-green)" opacity="{0.95 - i * 0.08:.2f}"/>'
        for i in range(4)
    ]

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img">
  <defs>
    <clipPath id="shooter-clip">
      <rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="18"/>
    </clipPath>
    <linearGradient id="shooter-border" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.28"/>
      <stop offset="50%" stop-color="#1e293b" stop-opacity="0.5"/>
      <stop offset="100%" stop-color="#4ade80" stop-opacity="0.28"/>
    </linearGradient>
    <radialGradient id="shooter-bg-glow" cx="76%" cy="32%" r="45%">
      <stop offset="0%" stop-color="#22c55e" stop-opacity="0.09"/>
      <stop offset="100%" stop-color="#090d16" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="ship-glow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="ship-hull" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#93c5fd"/>
      <stop offset="55%" stop-color="#3b82f6"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </linearGradient>
    <filter id="glow-green" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <filter id="glow-soft" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="1.6" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <style>
{chr(10).join(css_parts)}
    @keyframes orbPulse {{
      0%, 100% {{ transform: scale(1); opacity: 0.9; }}
      50% {{ transform: scale(1.16); opacity: 0.45; }}
    }}
    .orb-ring {{ transform-box: fill-box; transform-origin: center; animation: orbPulse 2.4s ease-in-out infinite; }}
  </style>

  <!-- Space arena background -->
  <g clip-path="url(#shooter-clip)">
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="#090d16"/>
    <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="url(#shooter-bg-glow)"/>
  </g>
  <rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="18" fill="none" stroke="url(#shooter-border)" stroke-width="1.1"/>

  <!-- Subtle stars -->
{chr(10).join(stars_svg)}

  <!-- 52x7 Live GitHub Contribution Grid -->
  <g>
{chr(10).join(cells_svg)}
  </g>

  <!-- Subtle floating target beacon orb -->
  <g opacity="0.88">
    <circle cx="{orb_x}" cy="{orb_y}" r="12" fill="none" stroke="#4ade80" stroke-width="2" filter="url(#glow-green)" class="orb-ring"/>
    <rect x="{orb_x - 4.5}" y="{orb_y - 4.5}" width="9" height="9" rx="2" fill="#22c55e" fill-opacity="0.85"/>
  </g>

  <!-- Lasers & Impact Rings -->
{chr(10).join(lasers_svg)}
{chr(10).join(rings_svg)}

  <!-- Animated Starfighter -->
  <g class="ship">
    <circle cx="0" cy="{ship_y + 2}" r="24" fill="url(#ship-glow)"/>
    <!-- Thruster flame -->
    <polygon points="-4,{ship_y + 13} 4,{ship_y + 13} 0,{ship_y + 25}" fill="#f97316" class="flame"/>
    <polygon points="-2,{ship_y + 13} 2,{ship_y + 13} 0,{ship_y + 20}" fill="#fde047" class="flame"/>
    <!-- Left & right swept wings -->
    <polygon points="0,{ship_y - 18} -16,{ship_y + 16} -5,{ship_y + 10} 0,{ship_y + 13} 5,{ship_y + 10} 16,{ship_y + 16}" fill="url(#ship-hull)" stroke="#93c5fd" stroke-width="0.9"/>
    <!-- Center fuselage highlight & cockpit -->
    <polygon points="0,{ship_y - 18} -5,{ship_y + 6} 0,{ship_y + 10} 5,{ship_y + 6}" fill="#60a5fa"/>
    <ellipse cx="0" cy="{ship_y - 2}" rx="2.4" ry="5" fill="#0f172a"/>
    <ellipse cx="0" cy="{ship_y - 3.5}" rx="1.1" ry="2.2" fill="#bae6fd"/>
  </g>

  <!-- HUD Wave/Lives Dots -->
{chr(10).join(hud_dots)}
</svg>
"""


def build_footer_cta(cfg: dict[str, Any]) -> str:
    height = 128
    username = cfg["username"]
    pill_w = max(188, 92 + len(username) * 10)
    pill_x = (WIDTH - pill_w) // 2
    pill_y = 37
    pill_h = 54

    extra_defs = """    <linearGradient id="pill-bg" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#111827" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="#070b14" stop-opacity="0.98"/>
    </linearGradient>
    <linearGradient id="pill-stroke" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#93c5fd" stop-opacity="0.72"/>
      <stop offset="50%" stop-color="#64748b" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.72"/>
    </linearGradient>"""

    icon_cx = pill_x + 31
    icon_cy = pill_y + pill_h / 2
    text_x = pill_x + 56

    inner = f"""  <!-- Centered GitHub CTA Pill -->
  <g>
    <rect x="{pill_x}" y="{pill_y}" width="{pill_w}" height="{pill_h}" rx="27" fill="url(#pill-bg)" stroke="url(#pill-stroke)" stroke-width="1.3"/>
    <!-- GitHub Octocat Badge -->
    <circle cx="{icon_cx}" cy="{icon_cy}" r="14" fill="#1e293b" fill-opacity="0.85" stroke="#475569" stroke-opacity="0.5" stroke-width="1"/>
    <g transform="translate({icon_cx - 8}, {icon_cy - 8}) scale(0.6667)">
      <path fill="#f8fafc" fill-rule="evenodd" clip-rule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"/>
    </g>
    <text x="{text_x}" y="{pill_y + 23}" class="sans" font-size="11" font-weight="500" fill="#94a3b8">GitHub</text>
    <text x="{text_x}" y="{pill_y + 40}" class="sans" font-size="14.5" font-weight="800" fill="#ffffff">@{esc(username)}</text>
  </g>"""

    return aurora_shell("footer", height, inner, extra_defs=extra_defs)


def main() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    username = cfg["username"]
    print(f"Fetching live GitHub profile data for @{username}...")
    data = fetch_github_data(username)

    lang_totals: dict[str, int] = data["lang_totals"]
    grand_total = sum(lang_totals.values()) or 1
    max_langs = int(cfg.get("maxLanguages", 5))
    top_langs = [
        (name, bytes_cnt * 100.0 / grand_total)
        for name, bytes_cnt in sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)[:max_langs]
    ]

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {
        "hero-terminal.svg": build_hero_terminal(cfg, data, top_langs),
        "about.svg": build_about_card(cfg),
        "language-stack.svg": build_language_stack(top_langs),
        "profile-signal.svg": build_profile_signal(data),
        "projects.svg": build_projects_card(cfg, data),
        "space-shooter.svg": build_space_shooter(data),
        "footer-cta.svg": build_footer_cta(cfg),
    }

    for filename, svg_content in outputs.items():
        out_path = ASSETS_DIR / filename
        out_path.write_text(svg_content, encoding="utf-8")
        print(f"  Generated {out_path.relative_to(ROOT)} ({len(svg_content):,} bytes)")

    print("Done! All profile SVG cards generated.")


if __name__ == "__main__":
    main()

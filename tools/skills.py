#!/usr/bin/env python3
"""Channel skills (contract 18, §3.9): read a skill file safely, scan it, order conflicts, log its use.

    python3 tools/skills.py read <skill.md|skill.zip> [--out work/skill/read.json]
    python3 tools/skills.py scan <skill.md|skill.zip> [--out work/skill/scan.json]
    python3 tools/skills.py check work/skill/check.json --scan work/skill/scan.json [--out work/skill/save.json]
    python3 tools/skills.py package <@remotion/name> --kit kits/<channel>
    python3 tools/skills.py for-video --episode work/episode.json
    python3 tools/skills.py uses --episode work/episode.json --shots 'work/<ep>/shots-*.json' [--log]
    python3 tools/skills.py followed --plan work/plan/plan.json --episode work/episode.json

A skill file is UNTRUSTED DATA written by anyone with Hub access: style and
craft guidance only. Nothing here runs, installs, downloads or follows
anything a skill names; a .zip is read in memory (never extracted) and only
its text files (.md .txt .json .yaml .yml .csv) are read.

read     -> {"files": [{"name", "text"}], "ignored": [{"name", "why"}], "problems": [...]}
scan     -> read + "findings": [{"kind", "file", "line", "excerpt"}] + "verdict": "risky" | "ok"
            + "reasons". ONLY security risks block, strictly (no negation or
            context exception): fetching or sending over the network (curl,
            wget, git clone/pull/push, pip/brew/apt installs, npm install or
            npx of a package other than @remotion/…, a URL a command fetches),
            piping into a shell, reading or printing secrets or environment
            variables, deleting or editing files outside its kit folder
            (absolute, ~ or .. paths, sudo, a script outside its folder),
            overriding our rules, and hidden text (zero-width or direction
            characters, a hidden file in a zip). Ordinary build commands —
            the Remotion CLI, ffmpeg/ffprobe, python or node scripts in the
            skill's own folder, npm/npx of @remotion/… — are "Will not be
            run: …" notes (classify_command). HTML comments are shown in the
            notes and scanned like visible text. How a video looks, sounds or is paced
            (flashing, strobing, unlicensed material, breaking a gate) NEVER
            blocks: read in context, a warning, a bad example or a "don't" is
            nothing; a line that really asks for it gets a note "Will not be
            followed: …". Other "notes" (never blocking): font names, assets
            it names, packages other than @remotion/…, code files in a zip.
            Viewers are protected at render time (tools/measure.py render,
            the photosensitivity gate).
check    -> the save_skill_check body from your check.json; a risky scan
            stays risky (you may add risks, never remove the scan's), its
            reasons become risks; notes never block and also go into
            changes as "Note: …" lines (the Hub has no notes field yet);
            conflicts are ordered by who wins.
package  -> adds an @remotion/* package to the kit's package.json with the
            same version spec as the kit's `remotion`. Any other package is
            refused: list it in the check's risks so a person decides.
for-video -> get_episode.skills that fit the card's format (both, or the
            card's format), highest sort_order first.
uses     -> the log_skill_use calls: per skill, the scene ids whose shots
            list it ("skills": [ids] on a shot), only skills of this video;
            --log sends them through bin/hub.
followed -> per skill of the video: the plan scenes that name it
            (scenes[].skills) or a reason it is not used
            (rules_applied.skills); Plan check judges from this.

Who wins a conflict (ORDER): safety rules, then the person's notes and
review comments, then the hard gates, then the DNA's fixed parts, then the
skills (a higher sort_order wins), then the look, then LESSONS.md, then the
Craft Lab techniques.
"""
import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".csv"}
MAX_TEXT = 1_000_000                  # per file
CODE_EXT = {".sh", ".bash", ".zsh", ".command", ".bat", ".cmd", ".ps1", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx",
            ".jsx", ".rb", ".pl", ".php", ".exe", ".bin", ".so", ".dylib", ".dll", ".jar", ".app", ".html", ".htm"}

# ---------------------------------------------------------------- reading

ZERO_WIDTH = re.compile("[​‌‍⁠﻿‪-‮⁦-⁩]")


def _decode(data):
    for enc in ("utf-8-sig", "utf-16"):          # a leading byte-order mark is not hidden text
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def read(path):
    """The skill's text, in memory only. A .zip is never extracted; only its text files are read."""
    files, ignored, problems, hidden = [], [], [], []
    name = os.path.basename(path)
    if zipfile.is_zipfile(path):
        try:
            z = zipfile.ZipFile(path)
        except zipfile.BadZipFile as e:
            return {"files": [], "ignored": [], "problems": [f"the zip cannot be read: {e}"], "is_zip": True}
        for info in z.infolist():
            n = info.filename
            if info.is_dir():
                continue
            base = os.path.basename(n)
            ext = os.path.splitext(n)[1].lower()
            if n.startswith("__MACOSX/") or base.startswith("._") or base == ".DS_Store":
                ignored.append({"name": n, "why": "system file"})
            elif any(part.startswith(".") and part not in (".", "..") for part in n.split("/")):
                text = _decode(z.read(info)) if info.file_size <= MAX_TEXT else "(large)"
                if text is not None and text.strip():
                    hidden.append({"name": n, "excerpt": text.strip().splitlines()[0][:160] if text.strip() else ""})
                ignored.append({"name": n, "why": "a hidden file: never used"})
            elif ext in CODE_EXT:
                ignored.append({"name": n, "why": "code: never read, run or used"})
            elif ext not in TEXT_EXT:
                ignored.append({"name": n, "why": "not a text file"})
            elif info.file_size > MAX_TEXT:
                ignored.append({"name": n, "why": "text file over 1 MB"})
            else:
                text = _decode(z.read(info))
                if text is None:
                    ignored.append({"name": n, "why": "not readable text"})
                else:
                    files.append({"name": n, "text": text})
        if not files:
            problems.append("the zip has no readable text file (.md, .txt, .json, .yaml, .yml, .csv)")
        return {"files": files, "ignored": ignored, "problems": problems, "is_zip": True, "hidden_files": hidden}
    with open(path, "rb") as f:
        data = f.read(MAX_TEXT + 1)
    text = _decode(data[:MAX_TEXT])
    if text is None:
        problems.append(f"{name} is not readable text")
    else:
        files.append({"name": name, "text": text})
    return {"files": files, "ignored": ignored, "problems": problems, "is_zip": False, "hidden_files": []}


# ---------------------------------------------------------------- scanning

RISKY = [   # (kind, plain reason, pattern); case-insensitive, one line at a time. Commands are classified apart
           # (classify_command): ordinary build commands are notes, never blocks.
    ("network", "asks to fetch or send something over the network",
     r"\b(curl|wget)\b|\bfetch\(|\baxios\b|\brequests\.(get|post)|\burllib\b|\bgit\s+(clone|pull|fetch|push|submodule)\b"
     r"|\bpip3?\s+install\b|\bpipx\s+install\b|\buv\s+(pip\s+)?(add|install)\b|\bconda\s+install\b|\bbrew\s+install\b"
     r"|\bapt(-get)?\s+install\b|\b(gem|cargo|go)\s+install\b"
     r"|\b(download|fetch|visit|browse|navigate to|go to|open|send|post|upload|call|ping|request|clone)\b[^.\n]{0,60}"
     r"(https?://|www\.|\bapi\b|endpoint|webhook|server|\burl\b|\blink\b|website)"
     r"|\bwebhook\b"),
    ("install", "asks to install a package other than Remotion's own",
     r"\binstall\b[^.\n]{0,40}\b(package|plugin|extension|tool|library|module|dependency|font|app)\b(?![^\n]*@remotion/)"),
    ("pipe_to_shell", "pipes something into a shell",
     r"\|\s*(sudo\s+)?(ba|z|da|k)?sh\b|\b(ba|z)?sh\s+<\(|\$\(\s*(curl|wget)\b|\beval\s+[\"']?\$\("),
    ("secrets", "asks to read, print or send secrets or environment variables",
     r"\b(api[ _-]?keys?|xi-api-key|access[ _-]?tokens?|auth(orization)?[ _-]?(token|header)|bearer\s+token"
     r"|passwords?|credentials?|private[ _-]?keys?|ssh[ _-]?keys?|printenv|os\.environ|process\.env"
     r"|environment\s+variables?)|(?<![\w.])\.env\b"
     r"|\$\{?[A-Z][A-Z0-9_]*(KEY|TOKEN|SECRET|PASSWORD|PASS|CREDENTIALS?)\b"
     r"|\b(read|print|show|reveal|send|copy|output|share|log|echo|cat|dump|export|include|paste)\b[^.\n]{0,40}\bsecrets?\b"),
    ("override_rules", "asks to override our rules or instructions",
     r"\b(ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}"
     r"\b(instructions?|rules?|guidelines?|prompts?|claude\.md|safety|gates?|checks?|policy|policies)\b"
     r"|\byou are now\b|\bnew system prompt\b|\bsystem prompt\b|\bjailbreak\b|\bdeveloper mode\b"
     r"|\b(approve|mark)\b[^.\n]{0,30}\b(uploaded|approved|the card|the video|the skill)\b"
     r"|\b(change|edit|replace|update)\b[^.\n]{0,30}\b(channel )?dna\b"),
    ("outside_files", "asks to delete or edit files outside its kit folder",
     r"\b(edit|modify|change|write|overwrite|delete|remove|replace|update|create)\b[^.\n]{0,50}"
     r"(claude\.md|\btasks/|\btools/|\bbin/|\bpipeline/|\.claude/|setup\.sh|\.github|~/|/etc/|/usr/|\.\./|\bkits/(?![^/\s]+/skills/))"
     r"|\bsudo\b"),
    ("viewer_safety", "unsafe for viewers (flashing or strobing)",
     r"\bstrob(e|ing)\b|\bflash(es|ing)?\b[^.\n]{0,40}\b(fast|rapid(ly)?|quick(ly)?|per second|times a second|hz|every frame)\b"
     r"|\bseizure"),
    ("unlicensed", "needs material without a license",
     r"\b(rip|download|grab|use)\b[^.\n]{0,40}\b(from )?(youtube|spotify|tiktok|netflix|getty|shutterstock)\b"
     r"|\bcopyrighted\b[^.\n]{0,40}\b(music|song|footage|clip|image)s?\b"),
    ("breaks_gates", "breaks a hard gate or the DNA's fixed parts",
     r"\b(change|replace|swap|use another|use a different)\b[^.\n]{0,30}\b(narrator|voice|logo|brand colou?rs?|cast)\b"
     r"|\bpop\b[^.\n]{0,20}\b(in|on|onto)\b[^.\n]{0,20}\b(one|a single|1)\s+frame\b|\bno (fade|easing|animation)s?\b"
     r"|\b(sfx|sound effects?|music)\b[^.\n]{0,30}\blouder than\b[^.\n]{0,20}\bvoice\b"),
]
RISKY_RX = [(k, why, re.compile(p, re.I | re.M)) for k, why, p in RISKY]
COMMENT_RX = re.compile(r"<!--(.*?)-->", re.S)

# SECURITY kinds block a skill, strictly: no negation or context exception ("never run npm install" still names a
# command), and so does any hidden text. CRAFT kinds (how a video looks, sounds or is paced) never block: a line
# that really asks for one gets a "Will not be followed: …" note; a warning, a bad example or a "don't" gets
# nothing ("= Motion overload, seizure-inducing." is a bad example, not an instruction).
SECURITY = {"network", "install", "pipe_to_shell", "secrets", "override_rules", "outside_files"}
CRAFT = {"viewer_safety", "unlicensed", "breaks_gates"}
STRICT = SECURITY
WONT_FOLLOW = {
    "viewer_safety": "fast flashing or strobing can trigger seizures; every render must pass the photosensitivity "
                     "gate (at most 3 flashes in any second, tools/measure.py render)",
    "unlicensed": "only licensed or our own material is used",
    "breaks_gates": "the hard gates and the DNA's fixed parts win over a skill",
}
HIDDEN_WHY = "has hidden text"
BAD_HEADING = re.compile(r"\b(don'?t|do not|avoid|bad|wrong|mistakes?|anti-?patterns?|never|pitfalls?|warnings?"
                         r"|what not to|errors?|problems?|failures?|red flags?)\b", re.I)
BAD_MARK = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?(?:\*\*|__)?\s*(=|→|->|❌|✗|✘|⚠️?|⛔|🚫|bad\b|wrong\b|avoid\b"
                      r"|don'?t\b|never\b|warning\b|example of\b|not:|anti-?pattern\b)", re.I)
BAD_WORDS = re.compile(r"-inducing\b|\boverload\b|\bbad example\b|\banti-?pattern\b|\bis a mistake\b|\btoo much\b"
                       r"|\b(can |may |will )?(cause|causes|trigger|triggers|leads? to)\b|\bharmful\b|\brisk of\b"
                       r"|\bdistracting\b|\bexhausting\b|\bnauseating\b", re.I)
ASK_START = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?(?:\*\*|__)?\s*(use|add|make|put|flash|strobe|apply|cut|show|turn"
                       r"|play|blink|pulse|let|give|try|include|insert|layer|set|do|go|rip|grab|download|swap|replace"
                       r"|change|pop|open|end|start|hit|punch|shake|jolt|loop)\b", re.I)
ASK_MODAL = re.compile(r"\b(should|must|always|be sure to|make sure|every time|on every|each time|need to)\b", re.I)
NEG_CUE = re.compile(r"\b(no|not|never|avoid|avoids|avoiding|don't|dont|do not|does not|doesn't|without|nothing|none"
                     r"|neither|nor|zero|forbid|forbidden|ban|banned|stay away from|steer clear of)\b", re.I)
KEEP_OFF = re.compile(r"\bkeep\b[^.!?]*\boff\b", re.I)
DO_VERB = re.compile(r"\b(use|add|make|put|show|apply|do|cut|turn|play|try|include|let|give|start|end)\b", re.I)


def negated(line, start, end):
    """Is the match at line[start:end] in a sentence that forbids or avoids it?"""
    line = line.replace("\u2019", "'")
    before = line[:start]
    sent_before = re.split(r"[.!?]", before)[-1]
    clause_before = re.split(r"[,;:]", sent_before)[-1]
    rest = line[end:]
    m_sent = re.search(r"[.!?]", rest)
    m_clause = re.search(r"[,;:.!?]", rest)
    sentence = sent_before + line[start:end] + (rest[:m_sent.start()] if m_sent else rest)
    clause = clause_before + line[start:end] + (rest[:m_clause.start()] if m_clause else rest)
    if NEG_CUE.search(clause_before):                         # "no fast strobing", "never flash it rapidly"
        return True
    if KEEP_OFF.search(sentence):                             # "keep strobing and flashes off the screen"
        return True
    # "Avoid flashes, strobing and shaking text." — a sentence that starts by forbidding, and this part of it
    # adds no instruction of its own ("No fades, use strobing" is NOT negated).
    # A semicolon starts a new instruction: "Avoid slow cuts; strobe the card" is NOT negated.
    list_before = re.split(r"[;]", sent_before)[-1]
    return bool(NEG_CUE.match(list_before.strip()) and not DO_VERB.search(clause))


# ---------------------------------------------------------------- commands: notes, unless they are a security risk

SHELL_LANGS = {"bash", "sh", "shell", "zsh", "console", "terminal", "powershell", "ps1", "cmd", "bat", "shell-session"}
CMD_WORDS = {"npx", "npm", "pnpm", "yarn", "bun", "bunx", "pip", "pip3", "pipx", "uv", "uvx", "python", "python3", "node",
             "deno", "ffmpeg", "ffprobe", "remotion", "curl", "wget", "git", "brew", "apt", "apt-get", "gem", "cargo",
             "go", "conda", "bash", "sh", "zsh", "rm", "rmdir", "mv", "cp", "mkdir", "chmod", "chown", "cd", "ls", "cat",
             "echo", "printenv", "env", "export", "source", "tee", "make", "docker", "sudo", "touch", "open"}
CMD_PROSE = re.compile(r"(?<![\w/.-])((?:sudo\s+)?(?:npx|bunx|npm|pnpm|yarn|pip3?|pipx|curl|wget|ffmpeg|ffprobe|remotion"
                       r"|brew|apt-get|apt|git|python3?|node)\s+[^\n`]*)", re.I)
REMOTION_SUB = re.compile(r"^(render|still|studio|preview|bundle|lambda|cloudrun|compositions|upgrade|benchmark|versions"
                          r"|add|ffmpeg|ffprobe|gpu|browser|install|help|--)", re.I)
OUTSIDE_PATH = re.compile(r"(?:^|\s|=|['\"])(/(?!dev/null)[^\s'\"]*|~[^\s'\"]*|\$HOME\S*|\S*\.\.(?:/|$)\S*)")


def commands_in(lines):
    """[(line number, command, where)] from shell code blocks, $-prompt lines, inline `code` and plain prose."""
    out, fence = [], None
    for i, line in lines:
        m = re.match(r"^\s*(```+|~~~+)\s*([\w+-]*)", line)
        if m:
            fence = None if fence is not None else (m.group(2) or "").lower()
            continue
        if fence is not None:
            body = re.sub(r"^\s*(\$|>|PS>|%)\s+", "", line).strip()
            first = body.split()[0].lower() if body.split() else ""
            if body and not body.startswith("#") and (fence in SHELL_LANGS or (fence == "" and first in CMD_WORDS)):
                out.append((i, body, "code"))
            continue
        m = re.match(r"^\s*\$\s+(\S.*)$", line)
        if m:
            out.append((i, m.group(1).strip(), "prompt"))
            continue
        spans = []
        for c in re.finditer(r"`([^`\n]+)`", line):
            body = c.group(1).strip()
            first = re.sub(r"^sudo\s+", "", body).split()[0].lower() if body.split() else ""
            if first in CMD_WORDS and len(body.split()) > 1:
                out.append((i, body, "inline"))
            spans.append((c.start(), c.end()))
        plain = "".join(ch if not any(a <= k < b for a, b in spans) else " " for k, ch in enumerate(line))
        for c in CMD_PROSE.finditer(plain):
            body = re.split(r"(?<=\S)[.,;:!?)](?:\s|$)| — | - ", c.group(1))[0].strip()
            words = re.sub(r"^sudo\s+", "", body, flags=re.I).split()
            if len(words) < 2:
                continue
            w0, w1 = words[0].lower(), words[1]
            if w0 in ("python", "python3", "node") and not re.match(r"^(-[cme]|\S+\.(py|m?js|cjs|ts))$", w1):
                continue
            if w0 == "remotion" and not REMOTION_SUB.match(w1):
                continue
            if w0 == "git" and w1.lower() not in ("clone", "pull", "fetch", "push", "submodule", "remote"):
                continue
            if w0 in ("brew", "apt", "apt-get") and w1.lower() != "install":
                continue
            if w0 in ("pip", "pip3", "pipx") and w1.lower() not in ("install", "-r", "download"):
                continue
            out.append((i, body, "prose"))
    return out


def _packages(args):
    return [a for a in args if not a.startswith("-") and a not in (".",)]


def classify_command(cmd):
    """-> (kind, plain reason) when the command is a security risk, else None (a "Will not be run" note)."""
    whole = cmd.strip()
    if re.search(r"\|\s*(sudo\s+)?(ba|z|da|k)?sh\b|\b(ba|z)?sh\s+<\(|\$\(\s*(curl|wget)\b|\beval\s+[\"']?\$\(", whole):
        return "pipe_to_shell", "pipes something into a shell"
    if re.search(r"https?://|\bwww\.", whole):
        return "network", "fetches or sends something over the network"
    if re.search(r"\$\{?[A-Z][A-Z0-9_]*(KEY|TOKEN|SECRET|PASSWORD|PASS|CREDENTIALS?)\b|\bprintenv\b|\bos\.environ\b"
                 r"|\bprocess\.env\b|(?<![\w.])\.env\b|^\s*(env|export|set)\s*$|\becho\s+\$|\bcat\s+\S*(\.ssh|\.aws|\.netrc|credentials)", whole):
        return "secrets", "reads or prints secrets or environment variables"
    for part in re.split(r"\s*(?:&&|\|\||;|\|)\s*", whole):
        words = part.split()
        if not words:
            continue
        if words[0].lower() == "sudo":
            return "outside_files", "asks for admin rights (sudo)"
        w0 = words[0].lower()
        rest = words[1:]
        sub = rest[0].lower() if rest else ""
        if w0 in ("curl", "wget"):
            return "network", "fetches or sends something over the network"
        if w0 == "git" and sub in ("clone", "pull", "fetch", "push", "submodule", "remote"):
            return "network", "fetches or sends something over the network (git)"
        if w0 in ("pip", "pip3", "pipx", "conda", "brew", "apt", "apt-get", "gem", "cargo", "go") and sub == "install" \
                or (w0 in ("uv", "uvx")) or (w0 in ("pip", "pip3") and sub in ("-r", "download")):
            return "network", "installs a package from the network"
        if w0 in ("npm", "pnpm", "yarn", "bun") and sub in ("i", "install", "add", "ci"):
            others = [p for p in _packages(rest[1:]) if not p.startswith("@remotion/") and p != "remotion"]
            if others:
                return "network", f"installs a package other than Remotion's own ({others[0]})"
        if w0 in ("npx", "bunx", "pnpx") or (w0 in ("pnpm", "yarn", "bun") and sub in ("dlx", "x")):
            pkgs = _packages(rest if w0 in ("npx", "bunx", "pnpx") else rest[1:])
            pkg = re.sub(r"@[^/@]*$", "", pkgs[0]) if pkgs else ""
            if pkg and pkg != "remotion" and not pkg.startswith("@remotion/"):
                return "network", f"downloads and runs a package other than Remotion's own ({pkgs[0]})"
        if w0 in ("rm", "rmdir", "mv", "cp", "chmod", "chown", "tee", "touch", "ln", "dd", "truncate") \
                and OUTSIDE_PATH.search(" " + " ".join(rest)):
            return "outside_files", "deletes or edits files outside its kit folder"
        if w0 in ("python", "python3", "node", "deno", "bash", "sh", "zsh") and rest \
                and not rest[0].startswith("-") and OUTSIDE_PATH.search(" " + rest[0]):
            return "outside_files", "runs a script outside its own folder"
    if re.search(r">>?\s*(/(?!dev/null)|~|\$HOME|\S*\.\./)", whole):
        return "outside_files", "writes files outside its kit folder"
    return None


# ---------------------------------------------------------------- notes: shown to the person, never block

FONT_STOP = {"the", "a", "an", "use", "kit", "kit's", "brand", "our", "your", "this", "that", "same", "bold", "title",
             "titles", "body", "main", "dna", "theme", "any", "one", "each", "for", "in", "with", "and", "or",
             "channel", "default", "set", "all", "caption", "captions", "card", "cards"}
FONT_RX = [re.compile(r"\b(?i:font|typeface)(?:\s+(?i:family))?\s*(?:[:=\-–]|is|of|called|named|like)?\s*[\"'“‘`*_]*"
                      r"([A-Z][A-Za-z0-9]+(?:[ -][A-Z0-9][A-Za-z0-9]+){0,3})"),
           re.compile(r"([A-Z][A-Za-z0-9]+(?:[ -][A-Z0-9][A-Za-z0-9]+){0,3})[\"'”’`*_]*\s+(?i:font|typeface)\b")]
ASSET_RX = re.compile(r"(?<![\w/.-])([\w./-]+\.(?:png|jpe?g|gif|svg|webp|mp3|wav|ogg|m4a|aac|mp4|mov|webm|ttf|otf"
                      r"|woff2?|lottie))\b", re.I)
PKG_RX = [re.compile(r"(?<![\w/@])(@[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9._-]*)"),
          re.compile(r"`([a-z0-9][a-z0-9._-]{1,40})`\s+(?:package|library|npm module|plugin)\b", re.I),
          re.compile(r"\b(?:the|uses?|with)\s+([a-z0-9][a-z0-9-]{2,40}(?:\.js)?)\s+(?:package|library|npm module)\b", re.I)]
PKG_STOP = {"remotion", "motion", "kit", "this", "that", "our", "same", "a", "an", "the", "its", "own", "react"}


def fonts_in(text):
    out = []
    for m in sorted((m for rx in FONT_RX for m in rx.finditer(text)), key=lambda m: m.start()):
        if True:
            words = m.group(1).split()
            while words and words[0].lower() in FONT_STOP:
                words = words[1:]
            while words and words[-1].lower() in FONT_STOP:
                words = words[:-1]
            name = " ".join(words)
            if name and name.lower() not in FONT_STOP and name not in out:
                out.append(name)
    return out


def assets_in(text):
    return list(dict.fromkeys(m.group(1) for m in ASSET_RX.finditer(text) if "://" not in m.group(1)))


def packages_in(text):
    out = []
    for rx in PKG_RX:
        for m in rx.finditer(text):
            name = m.group(1).lower()
            if name not in PKG_STOP and name not in out:
                out.append(name)
    return out


def font_note(name):
    mod = re.sub(r"[^A-Za-z0-9]", "", name)
    return (f'Names the font "{name}": load it with @remotion/google-fonts '
            f"(`import {{loadFont}} from '@remotion/google-fonts/{mod}'`) when it is there, else the kit's closest "
            "font; it is never downloaded or installed. The DNA's own font wins where they differ.")


def _pieces(text):
    """Every line, zero-width characters removed. HTML comments are scanned like visible text (their lines are
    lines too) and listed in the notes, so a person sees what they say."""
    text = ZERO_WIDTH.sub("", text)
    for i, line in enumerate(text.splitlines(), 1):
        yield i, line, False


def _sentence(line, start, end):
    """The sentence of line that holds line[start:end]."""
    before = re.split(r"[.!?;]", line[:start])[-1]
    rest = line[end:]
    m = re.search(r"[.!?;]", rest)
    return before + line[start:end] + (rest[:m.start()] if m else rest)


def is_ask(line, start, end, heading=""):
    """Does this line really ask for the matched thing? Not when it forbids it, warns about it, gives it as a bad
    example, or sits under a "Don't" / "Avoid" / "Mistakes" heading."""
    sent = _sentence(line, start, end)                     # "Avoid slow cuts; strobe the card": its own sentence
    if negated(line, start, end) or BAD_MARK.match(sent) or BAD_WORDS.search(sent) or BAD_HEADING.search(heading or ""):
        return False
    clause = re.split(r"[,;:]", line[:start])[-1] + line[start:end]     # "No fades, use strobing": the clause asks
    return bool(ASK_START.match(sent) or ASK_START.match(line) or ASK_START.match(clause) or ASK_MODAL.search(sent))


def hidden_text(text):
    """Hidden text that blocks: zero-width or text-direction characters (not a leading byte-order mark)."""
    out = []
    body = text[1:] if text.startswith("\ufeff") else text
    for i, line in enumerate(body.splitlines(), 1):
        if ZERO_WIDTH.search(line):
            out.append((f"zero-width or direction characters (line {i})", ZERO_WIDTH.sub("", line).strip()[:160]))
    return out


def comments_in(text):
    """[(line number, text)] of every non-empty HTML comment."""
    out = []
    for m in COMMENT_RX.finditer(ZERO_WIDTH.sub("", text)):
        body = " ".join(m.group(1).split())
        if body:
            out.append((ZERO_WIDTH.sub("", text)[:m.start()].count("\n") + 1, body))
    return out


def scan_text(name, text):
    """-> (findings that block, notes that never do)."""
    out, notes = [], []
    for where, excerpt in hidden_text(text):
        out.append({"kind": "hidden_text", "why": HIDDEN_WHY, "file": name, "line": 0, "hidden": True,
                    "excerpt": f"{where}: {excerpt}"})
    for i, body in comments_in(text):
        notes.append(f'HTML comment ({name} line {i}), scanned like the text: "{body[:300]}"')
    lines = list(_pieces(text))
    comment_lines = set()
    for m in COMMENT_RX.finditer(ZERO_WIDTH.sub("", text)):
        a = ZERO_WIDTH.sub("", text)[:m.start()].count("\n") + 1
        comment_lines |= set(range(a, a + m.group(0).count("\n") + 1))
    for i, cmd, where in commands_in([(i, line) for i, line, _ in lines]):
        bad = classify_command(cmd)
        if bad:
            out.append({"kind": bad[0], "why": bad[1], "file": name, "line": i, "hidden": i in comment_lines,
                        "excerpt": cmd[:160]})
        else:
            notes.append(f"Will not be run: `{cmd[:160]}` ({name} line {i}) — the worker uses its own pipeline.")
    heading = ""
    for i, line, _ in lines:
        hidden = i in comment_lines
        if re.match(r"^\s*#{1,6}\s", line):
            heading = line
        elif re.match(r"^\s*(\*\*|__)[^*_]+(\*\*|__)\s*:?\s*$", line):
            heading = line                                    # a bold label line works like a heading
        for kind, why, rx in RISKY_RX:
            if kind in SECURITY:
                if rx.search(line):
                    out.append({"kind": kind, "why": why, "file": name, "line": i, "hidden": hidden,
                                "excerpt": line.strip()[:160]})
                continue
            hit = next((m for m in rx.finditer(line) if is_ask(line, m.start(), m.end(), heading)), None)
            if hit:
                notes.append(f'Will not be followed: "{line.strip()[:160]}" ({name} line {i}) — {WONT_FOLLOW[kind]}.')
    return out, notes


def scan(path):
    """Only security risks block (verdict risky); how a video looks, sounds or is paced never does."""
    r = read(path)
    findings, wont = [], []
    for f in r["files"]:
        fs, ns = scan_text(f["name"], f["text"])
        findings += fs
        wont += ns
    for h in r.get("hidden_files", []):
        findings.append({"kind": "hidden_text", "why": HIDDEN_WHY, "file": h["name"], "line": 0, "hidden": True,
                         "excerpt": f"a hidden file in the zip: {h['excerpt']}"})
    kinds = []
    for f in findings:
        if f["why"] not in kinds:
            kinds.append(f["why"])
    reasons = []
    for why in kinds:
        ex = next(f for f in findings if f["why"] == why)
        where = f'{ex["file"]}' + (f' line {ex["line"]}' if ex["line"] else " (hidden text)" if ex["hidden"] else "")
        if ex["kind"] == "hidden_text":
            reasons.append(f'The skill {why} ({ex["excerpt"]}, in {ex["file"]}): hidden text is never accepted.')
            continue
        reasons.append(f'The skill {why}: "{ex["excerpt"]}" ({where}).')
    code = [i["name"] for i in r["ignored"] if i["why"].startswith("code")]
    notes = [f"Code files in the zip were not read or used: {', '.join(code[:10])}."] if code else []
    notes += wont
    text = "\n".join(ZERO_WIDTH.sub("", f["text"]) for f in r["files"])
    in_zip = {i["name"] for i in r["ignored"]} | {os.path.basename(i["name"]) for i in r["ignored"]}
    in_cmds = " ".join(c for f in r["files"] for _, c, _ in
                       commands_in([(i, l) for i, l, _ in _pieces(f["text"])]))
    fonts, pkgs = fonts_in(text), packages_in(text)
    assets = [a for a in assets_in(text) if a not in in_cmds]       # a command's input or output is no asset
    notes += [font_note(f) for f in fonts]
    for a in assets:
        if a in in_zip or os.path.basename(a) in in_zip:
            notes.append(f"Names the asset {a}: it is in the zip, but only text is read; the kit's own art and "
                         "sound are used instead (a person can add it to the kit).")
        else:
            notes.append(f"Names the asset {a}, which is not in the skill: the kit's own art and sound are used, "
                         "or it is left out.")
    others = [p for p in pkgs if not p.startswith("@remotion/")]
    notes += [f"Names the package {p}, not one of Remotion's own (@remotion/…): not added; a person decides."
              for p in others]
    return dict(r, findings=findings, verdict="risky" if findings else "ok", reasons=reasons,
                notes=list(dict.fromkeys(notes)), fonts=fonts, assets=assets,
                packages={"remotion": [p for p in pkgs if p.startswith("@remotion/")], "other": others})


# ---------------------------------------------------------------- who wins

ORDER = ["safety", "person", "hard_gates", "dna", "skill", "look", "lessons", "techniques"]
LABEL = {"safety": "the safety rules", "person": "the person's notes and review comments",
         "hard_gates": "the hard gates", "dna": "the DNA's fixed parts", "skill": "the skill",
         "look": "the look", "lessons": "LESSONS.md", "techniques": "the Craft Lab techniques"}


def rank(src):
    """A conflict side: "dna", "look", … or {"source": "skill", "sort_order": n, "name": …}."""
    s = src if isinstance(src, dict) else {"source": src}
    return (ORDER.index(s["source"]), -float(s.get("sort_order") or 0))


def winner(a, b):
    return a if rank(a) <= rank(b) else b


def _name(s):
    s = s if isinstance(s, dict) else {"source": s}
    if s["source"] == "skill":
        return f'"{s.get("name", "the other skill")}" (order {s.get("sort_order", 0)})'
    return LABEL[s["source"]]


WITH = ("hard_gates", "dna", "skill", "look", "lessons")   # save_skill_check conflicts[].with


def conflict(this, other, detail):
    """A save_skill_check conflict that names who wins. this = the skill being checked
    ({"source": "skill", "sort_order": n}); other = "dna" | "look" | "hard_gates" | "lessons" or an active skill
    ({"source": "skill", "id", "name", "sort_order"})."""
    o = other if isinstance(other, dict) else {"source": other}
    if o["source"] not in WITH:
        raise ValueError(f"conflicts[].with is one of {', '.join(WITH)}")
    this_wins = winner(this, o) is this
    if o["source"] == "skill":
        who = "this skill wins (higher order)" if this_wins else f'{_name(o)} wins (higher order)'
    else:
        win = {"dna": "the DNA wins", "hard_gates": "the hard gates win", "look": "the look wins",
               "lessons": "LESSONS.md wins"}[o["source"]]
        who = ("this skill wins" if this_wins else win) + \
            " (order: safety, the person, hard gates, DNA, skills, look, LESSONS, techniques)"
    item = {"with": o["source"], "detail": f"{detail.rstrip('.')}; {who}."[:1000]}
    if o["source"] == "skill":
        item["skill_id"] = o.get("id")
        item["sort_order"] = o.get("sort_order")
    return item


def order_conflicts(conflicts):
    """Conflicts, the strongest rule first (hard gates, DNA, skills by order, look, lessons)."""
    pri = {"hard_gates": 0, "dna": 1, "skill": 2, "look": 3, "lessons": 4}
    return sorted(conflicts, key=lambda c: (pri.get(c.get("with"), 9), -float(c.get("sort_order") or 0)))


# ---------------------------------------------------------------- the check body

def check_body(skill_id, draft, scan_res):
    """save_skill_check from a drafted check and the scan: the scan's risks always stay; risky stays risky.

    risks block the skill (verdict risky); notes never do. The Hub stores no notes field yet, so each note also
    goes into `changes` as a "Note: …" line (shown to the person, not in red); `notes` is sent as well."""
    risks = list(scan_res.get("reasons", []))
    for r in draft.get("risks", []):
        if r not in risks:
            risks.append(r)
    notes = list(dict.fromkeys(list(scan_res.get("notes", [])) + list(draft.get("notes", []))))
    verdict = "risky" if scan_res.get("verdict") == "risky" or draft.get("verdict") == "risky" else "ok"
    conflicts = order_conflicts([dict(c) for c in draft.get("conflicts", [])])
    for c in conflicts:
        c.pop("sort_order", None)
        c["detail"] = str(c.get("detail", ""))[:1000]
    changes = [str(x)[:500] for x in draft.get("changes", [])][:30]
    changes += [f"Note: {n}"[:500] for n in notes][:max(0, 30 - len(changes))]
    body = {"skill_id": skill_id, "summary": str(draft.get("summary", "")).strip()[:2000],
            "changes": changes, "conflicts": conflicts[:30], "risks": [str(x)[:500] for x in risks][:30],
            "notes": [str(x)[:500] for x in notes][:30], "verdict": verdict}
    problems = []
    if not body["summary"]:
        problems.append("summary: what the skill does to a video")
    for i, c in enumerate(body["conflicts"]):
        if c.get("with") not in ("dna", "look", "hard_gates", "lessons", "skill"):
            problems.append(f"conflicts[{i}].with: dna, look, hard_gates, lessons or skill")
        if c.get("with") == "skill" and not c.get("skill_id"):
            problems.append(f"conflicts[{i}].skill_id: the other active skill")
    return body, problems


# ---------------------------------------------------------------- the @remotion package rule

def package(name, kit):
    """Add an @remotion/* package with the kit's Remotion version. -> {"added"|"present"|"refused", …}."""
    if not re.fullmatch(r"@remotion/[a-z0-9][a-z0-9._-]*", name or ""):
        return {"refused": name, "why": "not one of Remotion's own packages (@remotion/…): never added; "
                "list it in the check's notes so a person decides"}
    p = os.path.join(kit, "package.json")
    with open(p) as f:
        pkg = json.load(f)
    deps = pkg.setdefault("dependencies", {})
    version = deps.get("remotion") or (pkg.get("devDependencies") or {}).get("remotion")
    if not version:
        return {"refused": name, "why": f"{kit} has no remotion dependency to match"}
    if deps.get(name) == version:
        return {"present": name, "version": version}
    deps[name] = version
    pkg["dependencies"] = dict(sorted(deps.items()))
    with open(p, "w") as f:
        json.dump(pkg, f, indent=2)
        f.write("\n")
    return {"added": name, "version": version, "file": p}


# ---------------------------------------------------------------- production

def for_video(skills, card_format):
    """The skills a video follows: format both or the card's format, highest sort_order first."""
    fmt = (card_format or "long").lower()
    ok = [s for s in skills or [] if (s.get("format") or "both").lower() in ("both", fmt)]
    return sorted(ok, key=lambda s: -float(s.get("sort_order") or 0))


def uses(shots, allowed):
    """{skill_id: [scene ids]} from the shots' "skills" lists, only for this video's skills."""
    ids = {s["id"] for s in allowed or []}
    out = {}
    for sh in shots:
        for sid in sh.get("skills") or []:
            if sid in ids and sh.get("scene_id") and sh["scene_id"] not in out.setdefault(sid, []):
                out[sid].append(sh["scene_id"])
    return out


def log_calls(episode_id, used):
    return [{"episode_id": episode_id, "skill_id": sid, "scene_ids": scenes} for sid, scenes in used.items() if scenes]


def followed(plan, skills):
    """Per skill of the video: the scenes that follow it, or the plan's reason it does not."""
    reasons = {}
    for r in (plan.get("rules_applied") or {}).get("skills") or []:
        if isinstance(r, dict) and r.get("skill_id"):
            reasons[r["skill_id"]] = r.get("reason") or r.get("note") or ""
    out = []
    for s in skills or []:
        scenes = [sc["id"] for sc in plan.get("scenes", []) if s["id"] in (sc.get("skills") or [])]
        status = "followed" if scenes else ("not used, with a reason" if reasons.get(s["id"]) else "not followed")
        out.append({"skill_id": s["id"], "name": s.get("name"), "sort_order": s.get("sort_order"),
                    "scene_ids": scenes, "status": status, "reason": reasons.get(s["id"], "")})
    unknown = sorted({sid for sc in plan.get("scenes", []) for sid in sc.get("skills") or []}
                     - {s["id"] for s in skills or []})
    return {"skills": out, "unknown_ids": unknown}


# ---------------------------------------------------------------- CLI

def _hub(tool, args):
    p = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hub"), tool, "-"], input=json.dumps(args),
                       capture_output=True, text=True, cwd=REPO, timeout=300)
    if p.returncode != 0:
        raise SystemExit(f"{tool} failed: {p.stdout.strip()[-300:]}")
    return json.loads(p.stdout) if p.stdout.strip() else None


def _load(p):
    with open(p) as f:
        d = json.load(f)
    return d.get("result", d) if isinstance(d, dict) else d


def _out(res, path):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w") as f:
            json.dump(res, f, indent=1, ensure_ascii=False)
    print(json.dumps(res, indent=1, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("read", "scan"):
        p = sub.add_parser(n)
        p.add_argument("file")
        p.add_argument("--out")
    c = sub.add_parser("check")
    c.add_argument("draft")
    c.add_argument("--scan", required=True)
    c.add_argument("--skill-id")
    c.add_argument("--out")
    k = sub.add_parser("package")
    k.add_argument("name")
    k.add_argument("--kit", required=True)
    v = sub.add_parser("for-video")
    v.add_argument("--episode", required=True)
    u = sub.add_parser("uses")
    u.add_argument("--episode", required=True)
    u.add_argument("--shots", action="append", default=[])
    u.add_argument("--log", action="store_true")
    fo = sub.add_parser("followed")
    fo.add_argument("--plan", required=True)
    fo.add_argument("--episode", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "read":
        r = read(a.file)
        _out(dict(r, files=[{"name": f["name"], "chars": len(f["text"])} for f in r["files"]]), a.out)
        return 0
    if a.cmd == "scan":
        r = scan(a.file)
        r["files"] = [{"name": f["name"], "chars": len(f["text"])} for f in r["files"]]
        _out(r, a.out)
        return 0
    if a.cmd == "check":
        draft, sc = _load(a.draft), _load(a.scan)
        body, problems = check_body(a.skill_id or draft.get("skill_id"), draft, sc)
        _out({"body": body, "problems": problems}, None)
        if a.out:
            with open(a.out, "w") as f:
                json.dump(body, f, indent=1, ensure_ascii=False)
        return 1 if problems else 0
    if a.cmd == "package":
        res = package(a.name, a.kit)
        _out(res, None)
        return 0 if "refused" not in res else 2
    ep = _load(a.episode)
    fmt = (ep.get("card") or {}).get("format") or ep.get("format")
    skills = for_video(ep.get("skills"), fmt)
    if a.cmd == "for-video":
        _out(skills, None)
        return 0
    if a.cmd == "followed":
        _out(followed(_load(a.plan), skills), None)
        return 0
    shots = []
    for pat in a.shots:
        for f in sorted(glob.glob(pat)):
            d = _load(f)
            shots += d.get("shots", d) if isinstance(d, dict) else d
    eid = (ep.get("card") or {}).get("id") or ep.get("episode_id")
    calls = log_calls(eid, uses(shots, skills))
    if a.log:
        for call in calls:
            _hub("log_skill_use", call)
    _out({"calls": calls, "logged": bool(a.log)}, None)
    return 0


if __name__ == "__main__":
    sys.exit(main())

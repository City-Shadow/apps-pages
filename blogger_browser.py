#!/usr/bin/env python3
"""Playwright helper for Blogger tasks the v3 API does not support:
- Creating a new blog per app
- Enabling custom ads.txt
- Adding a permanent /app-ads.txt -> /ads.txt custom redirect

Uses a persistent local Chromium profile (.blogger_profile/) so you sign in once.
"""

import os
import re
import time
import subprocess
import urllib.request


def extract_blog_id(url):
    match = re.search(r"/blog/(?:posts|settings|pages|comments|layout|theme)/(\d+)", url)
    return match.group(1) if match else None


def load_ads_txt_entries(app_ads_path):
    """Return non-empty, non-comment lines from root app-ads.txt."""
    if not app_ads_path or not os.path.exists(app_ads_path):
        return ""
    lines = []
    with open(app_ads_path, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                lines.append(stripped)
    return "\n".join(lines)


def _is_login_url(url):
    return "accounts.google.com" in url or "blogger.com/about" in url


def _wait_for_blogger_dashboard(page):
    """Ensure the user is signed in to Blogger; pause visibly if login/2FA is needed."""
    page.goto("https://www.blogger.com/", wait_until="domcontentloaded", timeout=60000)
    time.sleep(2)

    if _is_login_url(page.url) or not extract_blog_id(page.url):
        # Give redirect a couple seconds if session is already valid
        try:
            page.wait_for_url(re.compile(r"blogger\.com/blog/"), timeout=8000)
        except Exception:
            print(
                "\n[Blogger Login] Please sign in to Google / Blogger in the opened browser window.\n"
                "Once you see your Blogger dashboard (list of blogs/posts), return here."
            )
            input("Press Enter when you are signed in to Blogger: ")
            page.wait_for_load_state("domcontentloaded", timeout=30000)
            if not extract_blog_id(page.url):
                page.goto("https://www.blogger.com/", wait_until="domcontentloaded", timeout=60000)
                time.sleep(2)

    blog_id = extract_blog_id(page.url)
    if not blog_id:
        raise RuntimeError(f"Could not detect Blogger dashboard URL (current: {page.url}).")
    return blog_id


def _click_new_blog(page):
    """Open the blog switcher dropdown and click 'New blog...'."""
    new_blog_selectors = [
        lambda: page.get_by_role("option", name=re.compile(r"new blog", re.I)).first,
        lambda: page.get_by_role("menuitem", name=re.compile(r"new blog", re.I)).first,
        lambda: page.get_by_role("button", name=re.compile(r"new blog", re.I)).first,
        lambda: page.get_by_text(re.compile(r"new blog", re.I)).first,
    ]

    def _try_click_new_blog():
        for make_loc in new_blog_selectors:
            loc = make_loc()
            try:
                if loc.count() > 0 and loc.is_visible():
                    loc.click()
                    return True
            except Exception:
                continue
        return False

    if _try_click_new_blog():
        return True

    # Open the left blog switcher dropdown (try ARIA attributes first, then left-sidebar position)
    switcher_candidates = [
        page.locator('[aria-label*="Select a blog" i], [aria-label*="Switch blog" i], [aria-label*="Your blogs" i]'),
        page.locator('[aria-haspopup="listbox"], [aria-haspopup="menu"]'),
    ]
    for candidate in switcher_candidates:
        try:
            count = candidate.count()
            for i in range(count):
                el = candidate.nth(i)
                box = el.bounding_box()
                if el.is_visible() and box and box["x"] < 320 and 40 <= box["y"] <= 260:
                    el.click()
                    time.sleep(0.8)
                    if _try_click_new_blog():
                        return True
        except Exception:
            continue

    # Blogger sometimes omits aria-haspopup on the left-sidebar blog switcher button.
    # Look for clickable elements in the upper-left drawer area (below the top bar).
    try:
        drawer_buttons = page.locator('div[role="button"], button').all()
        for el in drawer_buttons:
            box = el.bounding_box()
            if not box or box["x"] > 260 or box["y"] < 60 or box["y"] > 220:
                continue
            if box["width"] < 60 or box["height"] < 24:
                continue
            try:
                el.click()
                time.sleep(0.7)
                if _try_click_new_blog():
                    return True
                page.keyboard.press("Escape")
                time.sleep(0.2)
            except Exception:
                continue
    except Exception:
        pass

    return False


def _create_blog_dialog(page, title, default_subdomain, previous_id=None):
    """Walk through Blogger's 'Create a new blog' Title -> Address -> Save dialog."""
    # Check if the dialog is already visible
    dialog = page.get_by_role("dialog").last
    dialog.wait_for(state="visible", timeout=15000)

    # Step 1: Title
    title_input = dialog.locator('input[type="text"], input:not([type])').first
    title_input.fill(title)
    time.sleep(0.3)

    next_btn = dialog.get_by_role("button", name=re.compile(r"^next$", re.I)).first
    next_btn.click()
    time.sleep(0.8)

    # Step 2: Address (.blogspot.com)
    subdomain = default_subdomain
    while True:
        dialog = page.get_by_role("dialog").last
        addr_input = dialog.locator('input[type="text"], input:not([type])').first
        addr_input.fill("")
        addr_input.fill(subdomain)
        time.sleep(1.5)

        dialog_text = dialog.inner_text()
        if re.search(r"not available|already taken|invalid", dialog_text, re.I):
            print(f"[WARN] Subdomain '{subdomain}.blogspot.com' is not available.")
            new_sub = input("Enter a different blogspot subdomain (or leave blank to cancel): ").strip().lower()
            if not new_sub:
                raise RuntimeError("Blog creation cancelled (subdomain unavailable).")
            subdomain = re.sub(r"[^a-z0-9-]+", "-", new_sub).strip("-")
            continue

        save_btn = dialog.get_by_role("button", name=re.compile(r"^save$", re.I)).first
        if save_btn.is_disabled():
            time.sleep(2.0)
            dialog_text = dialog.inner_text()
            if re.search(r"not available|already taken|invalid", dialog_text, re.I):
                print(f"[WARN] Subdomain '{subdomain}.blogspot.com' is not available.")
                new_sub = input("Enter a different blogspot subdomain (or leave blank to cancel): ").strip().lower()
                if not new_sub:
                    raise RuntimeError("Blog creation cancelled (subdomain unavailable).")
                subdomain = re.sub(r"[^a-z0-9-]+", "-", new_sub).strip("-")
                continue

        if not save_btn.is_disabled():
            save_btn.click()
            break

        print("[WARN] Save button is still disabled in Blogger's dialog.")
        new_sub = input("Check the browser window, or enter another subdomain to retry: ").strip().lower()
        if not new_sub:
            input("After clicking Save manually in the browser, press Enter here: ")
            break
        subdomain = re.sub(r"[^a-z0-9-]+", "-", new_sub).strip("-")

    # Wait for Blogger to switch to the new blog across any tab
    deadline = time.time() + 25
    new_blog_id = None
    while time.time() < deadline:
        for p in page.context.pages:
            current_id = extract_blog_id(p.url)
            if current_id and current_id != previous_id:
                new_blog_id = current_id
                break
        if new_blog_id:
            break
        time.sleep(0.5)

    # Return None for blog_id if URL didn't switch; caller can resolve it via Blogger API
    return new_blog_id, f"https://{subdomain}.blogspot.com/"


def _ensure_toggle_on(row_or_switch):
    checked = row_or_switch.get_attribute("aria-checked")
    if checked == "false":
        row_or_switch.click()
        time.sleep(0.8)
    elif checked is None:
        row_or_switch.click()
        time.sleep(0.8)


def _configure_ads_txt(page, ads_txt_content):
    """Enable custom ads.txt and save content in Blogger Settings -> Monetization."""
    if not ads_txt_content:
        print("[WARN] No ads.txt lines found in app-ads.txt. Skipping custom ads.txt setup.")
        return False

    try:
        toggle = page.locator('[role="switch"][aria-label*="custom ads.txt" i], [aria-label*="Enable custom ads.txt" i]').first
        if toggle.count() == 0:
            # Fallback: find row containing text and its switch
            row = page.get_by_text(re.compile(r"Enable custom ads\.txt", re.I)).first
            row.scroll_into_view_if_needed(timeout=10000)
            container = row.locator("xpath=ancestor::*[self::div or self::section][.//div[@role='switch'] or .//button[@role='switch']][1]")
            toggle = container.locator('[role="switch"]').first

        toggle.scroll_into_view_if_needed(timeout=10000)
        _ensure_toggle_on(toggle)
        time.sleep(0.8)

        custom_ads_row = page.get_by_text(re.compile(r"^Custom ads\.txt$", re.I)).first
        custom_ads_row.scroll_into_view_if_needed(timeout=10000)
        custom_ads_row.click()
        time.sleep(0.8)

        dialog = page.get_by_role("dialog").last
        dialog.wait_for(state="visible", timeout=10000)
        textarea = dialog.locator("textarea").first
        textarea.fill(ads_txt_content)
        time.sleep(0.3)

        save_btn = dialog.get_by_role("button", name=re.compile(r"^save$", re.I)).first
        save_btn.click()
        time.sleep(1.2)
        return True
    except Exception as e:
        print(f"[WARN] Could not auto-configure custom ads.txt ({e}).")
        print(f"       Please enable it manually in the open Settings page with:\n{ads_txt_content}")
        input("Press Enter once custom ads.txt is saved (or to skip): ")
        return False


def _configure_app_ads_redirect(page):
    """Add permanent /app-ads.txt -> /ads.txt custom redirect."""
    try:
        redirects_row = page.get_by_text(re.compile(r"^Custom redirects$", re.I)).first
        redirects_row.scroll_into_view_if_needed(timeout=10000)
        redirects_row.click()
        time.sleep(0.8)

        outer_dialog = page.get_by_role("dialog").last
        outer_dialog.wait_for(state="visible", timeout=10000)

        # Avoid duplicating if already present
        if "/app-ads.txt" in outer_dialog.inner_text():
            cancel_or_close = outer_dialog.get_by_role("button", name=re.compile(r"cancel|close|save", re.I)).first
            cancel_or_close.click()
            return True

        add_btn = outer_dialog.get_by_role("button", name=re.compile(r"^add$", re.I)).first
        add_btn.click()
        time.sleep(0.6)

        inner_dialog = page.get_by_role("dialog").last
        inputs = inner_dialog.locator('input[type="text"], input:not([type])')
        if inputs.count() >= 2:
            inputs.nth(0).fill("/app-ads.txt")
            inputs.nth(1).fill("/ads.txt")
        else:
            from_input = inner_dialog.get_by_label(re.compile(r"from", re.I)).first
            to_input = inner_dialog.get_by_label(re.compile(r"to", re.I)).first
            from_input.fill("/app-ads.txt")
            to_input.fill("/ads.txt")

        perm_switch = inner_dialog.locator('[role="switch"], input[type="checkbox"]').first
        if perm_switch.count() > 0:
            checked = perm_switch.get_attribute("aria-checked")
            if checked == "false":
                perm_switch.click()
            elif perm_switch.evaluate("el => el.tagName === 'INPUT' && !el.checked"):
                perm_switch.click()

        ok_btn = inner_dialog.get_by_role("button", name=re.compile(r"^(ok|save)$", re.I)).first
        ok_btn.click()
        time.sleep(0.8)

        outer_dialog = page.get_by_role("dialog").last
        save_btn = outer_dialog.get_by_role("button", name=re.compile(r"^save$", re.I)).first
        save_btn.click()
        time.sleep(1.2)
        return True
    except Exception as e:
        print(f"[WARN] Could not auto-configure /app-ads.txt -> /ads.txt redirect ({e}).")
        print("       Please add Custom redirect From '/app-ads.txt' To '/ads.txt' (Permanent: ON) in Settings.")
        input("Press Enter once the redirect is saved (or to skip): ")
        return False


def _is_cdp_ready(http_url):
    try:
        with urllib.request.urlopen(f"{http_url.rstrip('/')}/json/version", timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _launch_regular_chrome_with_cdp(profile_dir, port=9222):
    """Launch normal Google Chrome (without Playwright automation flags) using a
    dedicated profile directory and a local CDP port so Google sign-in works normally.
    """
    chrome_bin = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if not os.path.exists(chrome_bin):
        raise RuntimeError(f"Google Chrome not found at {chrome_bin}")

    http_url = f"http://127.0.0.1:{port}"
    if _is_cdp_ready(http_url):
        return http_url, None

    os.makedirs(profile_dir, exist_ok=True)
    proc = subprocess.Popen(
        [
            chrome_bin,
            f"--user-data-dir={profile_dir}",
            f"--remote-debugging-port={port}",
            "--no-first-run",
            "--no-default-browser-check",
            "https://www.blogger.com/",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    deadline = time.time() + 15
    while time.time() < deadline:
        if _is_cdp_ready(http_url):
            return http_url, proc
        if proc.poll() is not None:
            break
        time.sleep(0.3)

    raise RuntimeError(
        "Could not connect to Chrome on port "
        f"{port}. If a Chrome window from an earlier run is still open, close it and try again."
    )


def detect_chrome_cdp_url(explicit_url=""):
    """Return explicit CDP URL, or read Chrome's DevToolsActivePort if remote debugging is enabled."""
    if explicit_url and explicit_url.strip():
        return explicit_url.strip()
    active_port_path = os.path.expanduser(
        "~/Library/Application Support/Google/Chrome/DevToolsActivePort"
    )
    if os.path.exists(active_port_path):
        try:
            with open(active_port_path, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]
            if len(lines) >= 2 and lines[0].isdigit():
                return f"ws://127.0.0.1:{lines[0]}{lines[1]}"
            if len(lines) == 1 and lines[0].isdigit():
                return f"http://127.0.0.1:{lines[0]}"
        except Exception:
            pass
    return None


def create_blogger_blog(
    profile_dir,
    app_name,
    default_subdomain,
    ads_txt_content="",
    set_ads_txt=True,
    set_redirect=True,
    browser_channel="chrome",
    cdp_url="",
):
    """Connect to your signed-in Chrome (via DevTools remote debugging if active)
    or launch regular Google Chrome directly with a dedicated local profile and CDP
    port (avoiding Playwright's automation launch flags so Google sign-in succeeds).

    Returns dict: {"blog_id": str, "blog_url": str, "ads_txt_ok": bool, "redirect_ok": bool}
    """
    from playwright.sync_api import sync_playwright

    resolved_cdp = detect_chrome_cdp_url(cdp_url)
    launched_proc = None
    attached_existing = bool(resolved_cdp)

    if not resolved_cdp:
        print("Launching regular Google Chrome with local profile (.blogger_profile/)...")
        resolved_cdp, launched_proc = _launch_regular_chrome_with_cdp(profile_dir)

    with sync_playwright() as p:
        browser = None
        context = None
        page = None

        try:
            print(f"Connecting to Google Chrome ({resolved_cdp})...")
            browser = p.chromium.connect_over_cdp(resolved_cdp)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            if attached_existing:
                page = context.new_page()
            else:
                # Reuse the tab Chrome just opened to blogger.com
                page = context.pages[0] if context.pages else context.new_page()

            previous_id = _wait_for_blogger_dashboard(page)

            if not _click_new_blog(page):
                print(
                    "\n[WARN] Could not locate the 'New blog...' button automatically.\n"
                    f"Please open the blog dropdown and click 'New blog...' in the browser window for '{app_name}'."
                )
                input("Press Enter once the 'Create a new blog' dialog is open: ")

            blog_id, blog_url = _create_blog_dialog(page, app_name, default_subdomain, previous_id=previous_id)
            if not blog_id:
                print("[INFO] Could not read the new Blog ID from the URL; will look it up via the Blogger API.")

            ads_txt_ok = False
            redirect_ok = False
            if blog_id and (set_ads_txt or set_redirect):
                page.goto(f"https://www.blogger.com/blog/settings/{blog_id}", wait_until="domcontentloaded", timeout=60000)
                time.sleep(2.5)
                if set_ads_txt:
                    ads_txt_ok = _configure_ads_txt(page, ads_txt_content)
                if set_redirect:
                    redirect_ok = _configure_app_ads_redirect(page)

            return {
                "blog_id": blog_id or "",
                "blog_url": blog_url,
                "ads_txt_ok": ads_txt_ok,
                "redirect_ok": redirect_ok,
            }
        finally:
            if page:
                try:
                    page.close()
                except Exception:
                    pass
            if launched_proc and launched_proc.poll() is None:
                try:
                    launched_proc.terminate()
                except Exception:
                    pass


if __name__ == "__main__":
    import sys

    script_dir = os.path.dirname(os.path.abspath(__file__))
    profile = os.path.join(script_dir, ".blogger_profile")
    name = input("Blog Title (e.g. Retap App): ").strip()
    if not name:
        sys.exit("Blog title cannot be empty.")
    default_sub = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    sub = input(f"Blogspot subdomain [{default_sub}]: ").strip().lower() or default_sub
    ads_txt = load_ads_txt_entries(os.path.join(script_dir, "app-ads.txt"))
    result = create_blogger_blog(profile, name, sub, ads_txt_content=ads_txt)
    print(f"\nDone: {result}")

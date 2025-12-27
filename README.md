# ProxyManager

Universal proxy manager for Python. Supports HTTP, HTTPS, SOCKS5 proxies and mobile proxies with IP rotation.

## Installation

```bash
pip install requests python-dotenv
```

## Quick Start

```python
from proxy_manager import ProxyManager

# Simple proxy
pm = ProxyManager(proxy_url='http://user:pass@host:port')

# Check connection
if pm.check_connection():
    print(f'IP: {pm.get_current_ip()}')
```

## Proxy Format

```
{proto}://{login}:{password}@{ip}:{port}
{proto}://{login}:{password}@{ip}:{port};{change_ip_url}
```

### Examples

| Type | Format |
|------|--------|
| HTTP | `http://user:pass@1.2.3.4:8080` |
| SOCKS5 | `socks5://user:pass@1.2.3.4:1080` |
| SOCKS | `socks://user:pass@1.2.3.4:1080` (→ socks5) |
| Mobile | `http://user:pass@1.2.3.4:8080;api.proxy.com/change-ip?token=xxx` |

## Usage Modes

### 1. Single Proxy

```python
pm = ProxyManager(proxy_url='http://user:pass@host:port')
```

### 2. Mobile Proxy with IP Rotation

```python
# Option 1: Separate URLs
pm = ProxyManager(
    proxy_url='http://user:pass@host:port',
    change_ip_url='http://api.proxy.com/change-ip?token=xxx'
)

# Option 2: Combined format
pm = ProxyManager(
    proxy_url='http://user:pass@host:port;api.proxy.com/change-ip?token=xxx'
)

# Change IP
pm.change_ip()  # or pm.rotate_proxy()
```

### 3. Proxy List with Rotation

```python
pm = ProxyManager(
    proxy_list=[
        'http://user1:pass1@proxy1:8080',
        'http://user2:pass2@proxy2:8080',
        'socks5://user3:pass3@proxy3:1080'
    ],
    rotation_mode='sequential'  # or 'random'
)

# Rotate to next proxy
pm.rotate_proxy()
```

## Environment Variables

```env
# Single proxy
PROXY_URL=http://user:pass@host:port

# Proxy list (comma-separated)
PROXY_LIST=http://proxy1:8080,http://proxy2:8080

# IP change URL (for mobile proxies)
CHANGE_IP_URL=http://api.proxy.com/change-ip?token=xxx
```

```python
# Auto-loads from .env
pm = ProxyManager()
```

## Playwright Integration

```python
from playwright.async_api import async_playwright
from proxy_manager import ProxyManager

pm = ProxyManager(proxy_url='http://user:pass@host:port')

async with async_playwright() as p:
    browser = await p.chromium.launch()
    context = await browser.new_context(proxy=pm.get_proxy_config())
    page = await context.new_page()
    await page.goto('https://example.com')
```

## Requests Integration

```python
import requests
from proxy_manager import ProxyManager

pm = ProxyManager(proxy_url='http://user:pass@host:port')

response = requests.get(
    'https://api.ipify.org',
    proxies=pm.get_requests_proxies()
)
```

## API Reference

### Constructor

```python
ProxyManager(
    proxy_url=None,           # Proxy URL
    change_ip_url=None,       # IP change URL
    proxy_list=None,          # List of proxies
    rotation_mode='sequential', # 'sequential' or 'random'
    timeout=30,               # Timeout in seconds
    verify_on_init=False      # Verify connection on init
)
```

### Methods

| Method | Description |
|--------|-------------|
| `get_proxy_config()` | Config for Playwright |
| `get_requests_proxies()` | Config for requests |
| `get_current_ip(use_proxy=True)` | Current IP address |
| `rotate_proxy()` | Rotate proxy/IP |
| `change_ip()` | Alias for rotate_proxy() |
| `check_connection()` | Check connection |
| `is_configured()` | Is proxy configured |
| `has_rotation()` | Is rotation available |
| `get_status()` | Status dict |

### Properties

| Property | Description |
|----------|-------------|
| `proxy_url` | Current proxy URL |
| `proxy_host` | Host |
| `proxy_port` | Port |
| `proxy_scheme` | Protocol (http/socks5) |
| `proxy_user` | Username |
| `proxy_pass` | Password |
| `change_ip_url` | IP change URL |

## Full Example

```python
from proxy_manager import ProxyManager

# Initialize
pm = ProxyManager(
    proxy_url='http://user:pass@mobile-proxy:8080;api.proxy.com/change?token=xxx'
)

print(f'Status: {pm.get_status()}')

# Check connection
if pm.check_connection():
    print(f'✅ Connected via {pm.get_current_ip()}')
    
    # Change IP (for mobile proxies)
    if pm.has_rotation():
        pm.rotate_proxy()
        print(f'✅ New IP: {pm.get_current_ip()}')
```

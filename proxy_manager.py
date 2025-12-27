"""
Universal Proxy Manager

This module handles proxy connections for both regular and mobile proxies.
Supports:
- Regular HTTP/HTTPS/SOCKS5 proxies
- Mobile proxies with IP rotation via API
- Proxy list rotation
- Connection health checking
"""

import logging
import requests
import time
import os
import random
from urllib.parse import urlparse


class ProxyManager:
    """
    Universal proxy manager supporting regular and mobile proxies.
    
    Modes:
    - Single proxy: Use one proxy with optional IP rotation (mobile proxy)
    - Proxy list: Rotate through a list of regular proxies
    
    Supports:
    - HTTP/HTTPS proxies
    - SOCKS5 proxies
    - IP rotation via API endpoint (for mobile proxies)
    - Proxy list rotation
    - Connection health checking
    """
    
    # Proxy types
    TYPE_SINGLE = "single"      # Single proxy (regular or mobile)
    TYPE_LIST = "list"          # List of proxies to rotate
    
    def __init__(
        self, 
        proxy_url=None, 
        change_ip_url=None, 
        proxy_list=None,
        rotation_mode="sequential",  # "sequential" or "random"
        timeout=30,
        verify_on_init=False
    ):
        """
        Initialize the proxy manager.
        
        Args:
            proxy_url (str): Single proxy URL in format: 
                            http://user:pass@host:port or 
                            socks5://user:pass@host:port
            change_ip_url (str): URL to call for IP rotation (mobile proxies only)
            proxy_list (list): List of proxy URLs for rotation
            rotation_mode (str): How to rotate proxies - "sequential" or "random"
            timeout (int): Request timeout in seconds
            verify_on_init (bool): Verify proxy connection on initialization
        """
        self.timeout = timeout
        self.rotation_mode = rotation_mode
        self.logger = logging.getLogger('ProxyManager')
        
        # Current proxy state
        self.proxy_url = None
        self.change_ip_url = change_ip_url or os.environ.get("CHANGE_IP_URL", "")
        self.proxy_index = 0
        self.proxy_list = []
        
        # Parsed proxy components
        self.proxy_host = None
        self.proxy_port = None
        self.proxy_user = None
        self.proxy_pass = None
        self.proxy_scheme = "http"
        
        # Determine proxy type and initialize
        if proxy_list:
            self.proxy_type = self.TYPE_LIST
            self.proxy_list = proxy_list
            self._set_proxy(self.proxy_list[0])
        elif proxy_url:
            self.proxy_type = self.TYPE_SINGLE
            self._set_proxy(proxy_url)
        else:
            # Try to load from environment
            env_proxy = os.environ.get("PROXY_URL", "")
            env_list = os.environ.get("PROXY_LIST", "")
            
            if env_list:
                self.proxy_type = self.TYPE_LIST
                self.proxy_list = [p.strip() for p in env_list.split(",") if p.strip()]
                if self.proxy_list:
                    self._set_proxy(self.proxy_list[0])
            elif env_proxy:
                self.proxy_type = self.TYPE_SINGLE
                self._set_proxy(env_proxy)
            else:
                self.proxy_type = self.TYPE_SINGLE
                self.logger.warning("No proxy configured")
        
        # Verify connection if requested
        if verify_on_init and self.is_configured():
            self.check_connection()
    
    def _set_proxy(self, proxy_url):
        """
        Set and parse a proxy URL.
        
        Supports combined format with change_ip_url:
        {proto}://{login}:{password}@{ip}:{port};{change_ip_url}
        
        Examples:
        - http://user:pass@host:port
        - socks5://user:pass@host:port
        - http://user:pass@host:port;http://api.proxy.com/change-ip
        """
        # Check for combined format with semicolon separator
        if proxy_url and ';' in proxy_url:
            parts = proxy_url.split(';', 1)
            self.proxy_url = parts[0].strip()
            # If change_ip_url is not already set, use the one from the combined format
            if not self.change_ip_url and len(parts) > 1:
                change_url = parts[1].strip()
                # Add http:// if no protocol specified
                if change_url and not change_url.startswith(('http://', 'https://')):
                    change_url = 'http://' + change_url
                self.change_ip_url = change_url
                self.logger.info(f"Parsed change_ip_url: {change_url[:50]}...")
        else:
            self.proxy_url = proxy_url
            
        self._parse_proxy_url()
    
    def _parse_proxy_url(self):
        """Parse proxy URL into components."""
        self.proxy_host = None
        self.proxy_port = None
        self.proxy_user = None
        self.proxy_pass = None
        self.proxy_scheme = "http"
        
        if not self.proxy_url:
            return
            
        try:
            parsed = urlparse(self.proxy_url)
            self.proxy_scheme = parsed.scheme or "http"
            # Normalize socks to socks5 for Playwright
            if self.proxy_scheme == "socks":
                self.proxy_scheme = "socks5"
            self.proxy_host = parsed.hostname
            self.proxy_port = parsed.port or (1080 if "socks" in self.proxy_scheme else 8080)
            self.proxy_user = parsed.username
            self.proxy_pass = parsed.password
            
            self.logger.info(f"Proxy: {self.proxy_scheme}://{self.proxy_host}:{self.proxy_port}")
            if self.proxy_user:
                self.logger.debug(f"Proxy auth: {self.proxy_user}")
        except Exception as e:
            self.logger.error(f"Failed to parse proxy URL: {e}")
    
    def get_proxy_config(self):
        """
        Get proxy configuration for Playwright browser context.
        
        Returns:
            dict: Proxy configuration for Playwright or empty dict if no proxy
        """
        if not self.proxy_url or not self.proxy_host:
            return {}
            
        config = {
            "server": f"{self.proxy_scheme}://{self.proxy_host}:{self.proxy_port}"
        }
        
        if self.proxy_user and self.proxy_pass:
            config["username"] = self.proxy_user
            config["password"] = self.proxy_pass
            
        return config
    
    def get_requests_proxies(self):
        """
        Get proxy configuration for requests library.
        
        Returns:
            dict: Proxies dict for requests library
        """
        if not self.proxy_url:
            return {}
            
        return {
            "http": self.proxy_url,
            "https": self.proxy_url
        }
    
    def get_current_ip(self, use_proxy=True):
        """
        Get the current external IP address.
        
        Args:
            use_proxy (bool): Whether to check IP through proxy or direct
        
        Returns:
            str: Current IP address or None if failed
        """
        ip_services = [
            'https://api.ipify.org',
            'https://ipinfo.io/ip',
            'https://ifconfig.me/ip',
            'https://icanhazip.com',
            'https://ipecho.net/plain'
        ]
        
        proxies = self.get_requests_proxies() if use_proxy else {}
        
        for service in ip_services:
            try:
                response = requests.get(service, proxies=proxies, timeout=self.timeout)
                if response.status_code == 200:
                    ip = response.text.strip()
                    if self._is_valid_ip(ip):
                        self.logger.debug(f"IP: {ip} (via {service})")
                        return ip
            except Exception as e:
                self.logger.debug(f"Failed to get IP from {service}: {e}")
                continue
                
        self.logger.error("Failed to get IP from any service")
        return None
    
    def _is_valid_ip(self, ip):
        """Check if string is a valid IPv4 address."""
        if not ip:
            return False
        parts = ip.split('.')
        if len(parts) != 4:
            return False
        try:
            return all(0 <= int(part) <= 255 for part in parts)
        except ValueError:
            return False
    
    def rotate_proxy(self):
        """
        Rotate to the next proxy in the list.
        
        For mobile proxies with change_ip_url, calls the IP change API.
        For proxy lists, switches to the next proxy in the list.
        
        Returns:
            bool: True if rotation was successful
        """
        if self.proxy_type == self.TYPE_LIST and len(self.proxy_list) > 1:
            return self._rotate_proxy_list()
        elif self.change_ip_url:
            return self._change_mobile_ip()
        else:
            self.logger.warning("No rotation method available")
            return False
    
    def _rotate_proxy_list(self):
        """Rotate through proxy list."""
        if not self.proxy_list or len(self.proxy_list) <= 1:
            return False
        
        old_proxy = self.proxy_url
        
        if self.rotation_mode == "random":
            # Pick a random proxy different from current
            available = [p for p in self.proxy_list if p != self.proxy_url]
            new_proxy = random.choice(available) if available else self.proxy_list[0]
            self.proxy_index = self.proxy_list.index(new_proxy)
        else:
            # Sequential rotation
            self.proxy_index = (self.proxy_index + 1) % len(self.proxy_list)
            new_proxy = self.proxy_list[self.proxy_index]
        
        self._set_proxy(new_proxy)
        self.logger.info(f"Rotated proxy: {self.proxy_index + 1}/{len(self.proxy_list)}")
        return True
    
    def _change_mobile_ip(self):
        """
        Request a new IP from mobile proxy via API.
        
        Returns:
            bool: True if IP change was successful
        """
        if not self.change_ip_url:
            self.logger.warning("No IP change URL configured")
            return False
            
        old_ip = self.get_current_ip()
        self.logger.info(f"Current IP: {old_ip}")
        
        try:
            self.logger.info(f"Requesting IP change...")
            response = requests.get(self.change_ip_url, timeout=60)
            
            if response.status_code == 200:
                self.logger.info(f"IP change response: {response.text[:100]}")
                
                # Wait for new connection
                time.sleep(10)
                
                # Verify IP changed
                for attempt in range(5):
                    new_ip = self.get_current_ip()
                    if new_ip and new_ip != old_ip:
                        self.logger.info(f"IP changed: {old_ip} -> {new_ip}")
                        return True
                    time.sleep(5)
                
                final_ip = self.get_current_ip()
                if final_ip and final_ip != old_ip:
                    self.logger.info(f"IP changed: {old_ip} -> {final_ip}")
                    return True
                    
                self.logger.warning(f"IP unchanged: {old_ip}")
                return False
            else:
                self.logger.error(f"IP change failed: {response.status_code}")
                return False
                
        except Exception as e:
            self.logger.error(f"IP change error: {e}")
            return False
    
    # Alias for backwards compatibility
    def change_ip(self):
        """Alias for rotate_proxy() - backwards compatible."""
        return self.rotate_proxy()
    
    def check_connection(self):
        """
        Check if the proxy connection is working.
        
        Returns:
            bool: True if proxy is working
        """
        try:
            ip = self.get_current_ip()
            if ip:
                self.logger.info(f"Proxy OK. IP: {ip}")
                return True
            self.logger.error("Proxy connection failed")
            return False
        except Exception as e:
            self.logger.error(f"Proxy check failed: {e}")
            return False
    
    def is_configured(self):
        """Check if proxy is configured."""
        return bool(self.proxy_url and self.proxy_host)
    
    def has_rotation(self):
        """Check if proxy rotation is available."""
        return bool(self.change_ip_url) or len(self.proxy_list) > 1
    
    def get_status(self):
        """
        Get current proxy status.
        
        Returns:
            dict: Status information
        """
        return {
            "configured": self.is_configured(),
            "type": self.proxy_type,
            "host": self.proxy_host,
            "port": self.proxy_port,
            "scheme": self.proxy_scheme,
            "has_auth": bool(self.proxy_user),
            "has_rotation": self.has_rotation(),
            "proxy_count": len(self.proxy_list) if self.proxy_list else 1,
            "current_index": self.proxy_index + 1 if self.proxy_list else 1
        }
    
    def __str__(self):
        """String representation."""
        if not self.is_configured():
            return "ProxyManager(not configured)"
        return f"ProxyManager({self.proxy_scheme}://{self.proxy_host}:{self.proxy_port})"
    
    def __repr__(self):
        return self.__str__()


# Test if run directly
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    pm = ProxyManager()
    
    print(f"\n=== Proxy Manager Status ===")
    status = pm.get_status()
    for key, value in status.items():
        print(f"  {key}: {value}")
    
    if pm.is_configured():
        print(f"\nChecking connection...")
        if pm.check_connection():
            print(f"✅ Proxy working!")
            
            if pm.has_rotation():
                print(f"\nTesting rotation...")
                if pm.rotate_proxy():
                    print(f"✅ Rotation successful!")
                else:
                    print(f"⚠️ Rotation failed")
        else:
            print(f"❌ Proxy not working")
    else:
        print("\n⚠️ No proxy configured")
        print("Set PROXY_URL or PROXY_LIST environment variable")
        print("Examples:")
        print("  PROXY_URL='http://user:pass@host:port'")
        print("  PROXY_LIST='http://proxy1:port,http://proxy2:port'")

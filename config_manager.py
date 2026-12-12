#!/usr/bin/env python3
"""
Configuration Manager
Handle loading and saving SSH host configurations
"""

import json
import os
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Dict, List, Optional


class ConfigManager:
    """Manage SSH host configurations"""
    
    DEFAULT_CONFIG_PATH = os.path.expanduser('~/.ssh-dir-browser.json')
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or self.DEFAULT_CONFIG_PATH
        self._load_failed = False
        self.config = self._load_config()
    
    def _load_config(self) -> Dict:
        """Load configuration from file"""
        if not os.path.exists(self.config_path):
            return {
                'version': '1.0',
                'hosts': [],
                'preferences': {
                    'default_start_path': '~',
                    'save_last_path': True,
                }
            }
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Warning: Failed to load config: {e}")
            self._load_failed = True
            return {'version': '1.0', 'hosts': [], 'preferences': {}}
    
    def save_config(self) -> bool:
        """Save configuration to file"""
        if self._load_failed:
            print(f"Fix or restore {self.config_path} before saving changes.")
            return False

        temp_path = None
        try:
            path = Path(self.config_path).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
                temp_path = Path(f.name)
                json.dump(self.config, f, indent=2)
                f.write('\n')
            os.replace(temp_path, path)
            return True
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            print(f"Error saving config: {error}")
            return False
        finally:
            if temp_path is not None:
                with suppress(OSError):
                    temp_path.unlink(missing_ok=True)
    
    def get_hosts(self) -> List[Dict]:
        """Get list of configured hosts"""
        return self.config.get('hosts', [])
    
    def add_host(self, name: str, hostname: str, username: str, 
                 port: int = 22, key_file: Optional[str] = None,
                 default_path: Optional[str] = None, *,
                 vscode_host: Optional[str] = None, replace: bool = False) -> bool:
        """Add a new host configuration"""
        existing = self.get_host(name)
        if existing and not replace:
            print(f"Host '{name}' already exists")
            return False
        
        host_config = {
            'name': name,
            'hostname': hostname,
            'username': username,
            'port': port,
        }
        
        if key_file:
            host_config['key_file'] = key_file
        if default_path:
            host_config['default_path'] = default_path
        if vscode_host:
            host_config['vscode_host'] = vscode_host

        updated = [host_config if host['name'] == name else host for host in self.get_hosts()]
        if not existing:
            updated.append(host_config)
        return self._save_hosts(updated)

    def _save_hosts(self, hosts: List[Dict]) -> bool:
        original = self.get_hosts()
        self.config['hosts'] = hosts
        if self.save_config():
            return True
        self.config['hosts'] = original
        return False
    
    def remove_host(self, name: str) -> bool:
        """Remove a host configuration"""
        hosts = self.get_hosts()
        updated = [host for host in hosts if host['name'] != name]
        return len(updated) < len(hosts) and self._save_hosts(updated)
    
    def get_host(self, name: str) -> Optional[Dict]:
        """Get a specific host configuration"""
        for host in self.get_hosts():
            if host['name'] == name:
                return host
        return None
    
    def update_host_last_path(self, name: str, path: str) -> bool:
        """Update the last visited path for a host"""
        host = self.get_host(name)
        if host is None:
            return False
        if host.get('last_path') == path:
            return True
        updated = {**host, 'last_path': path}
        return self._save_hosts([updated if entry['name'] == name else entry for entry in self.get_hosts()])
    
    def get_preference(self, key: str, default=None):
        """Get a preference value"""
        return self.config.get('preferences', {}).get(key, default)
    
    def set_preference(self, key: str, value) -> bool:
        """Set a preference value"""
        if 'preferences' not in self.config:
            self.config['preferences'] = {}
        self.config['preferences'][key] = value
        return self.save_config()


def main():
    """Test configuration manager"""
    config = ConfigManager()
    
    print("SSH Directory Browser - Configuration Manager")
    print("=" * 50)
    
    # List hosts
    hosts = config.get_hosts()
    print(f"\nConfigured hosts: {len(hosts)}")
    for host in hosts:
        print(f"  - {host['name']}: {host['username']}@{host['hostname']}:{host.get('port', 22)}")
    
    # Show preferences
    print(f"\nPreferences:")
    prefs = config.config.get('preferences', {})
    for key, value in prefs.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
VS Code Remote Integration
Helper functions for opening directories in VS Code via Remote-SSH
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PureWindowsPath
from typing import Optional, Tuple
from urllib.parse import quote


WINDOWS_CLI_PATH = re.compile(
    r'"%~dp0\.\.\\((?:[0-9a-f]{7,40}\\)?resources\\app\\out\\cli\.js)"',
    re.IGNORECASE,
)


class VSCodeRemote:
    """Handle VS Code Remote-SSH integration."""

    @staticmethod
    def _cli():
        if sys.platform != "win32":
            code = shutil.which("code")
            if code:
                return [code], None
        else:
            wrapper = shutil.which("code.cmd")
            shim = Path(wrapper).resolve() if wrapper else None
            if shim:
                root = shim.parent.parent
            else:
                executable = shutil.which("Code.exe")
                root = Path(executable).resolve().parent if executable else None
                shim = root / "bin" / "code.cmd" if root else None
            if root:
                code = root / "Code.exe"
                cli = root / "resources" / "app" / "out" / "cli.js"
                if shim and shim.is_file():
                    match = WINDOWS_CLI_PATH.search(shim.read_text(encoding="utf-8-sig", errors="replace"))
                    if match:
                        cli = root.joinpath(*PureWindowsPath(match.group(1)).parts)
                if code.is_file() and cli.is_file():
                    # Use the CLI selected by the official shim without sending remote URIs through cmd.exe.
                    env = os.environ.copy()
                    env.pop("VSCODE_DEV", None)
                    env["ELECTRON_RUN_AS_NODE"] = "1"
                    return [str(code), str(cli)], env
        raise FileNotFoundError("VS Code CLI not found. Make sure code is on PATH.")

    @staticmethod
    def _run_cli(*args):
        command, env = VSCodeRemote._cli()
        return subprocess.run(
            [*command, *args], env=env, timeout=10, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )

    @staticmethod
    def is_vscode_installed() -> bool:
        try:
            return VSCodeRemote._run_cli("--version").returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    @staticmethod
    def is_remote_ssh_installed() -> bool:
        try:
            result = VSCodeRemote._run_cli("--list-extensions")
            return result.returncode == 0 and "ms-vscode-remote.remote-ssh" in result.stdout.lower().splitlines()
        except (OSError, subprocess.TimeoutExpired):
            return False

    @staticmethod
    def get_ssh_config_hosts() -> list:
        """Get configured SSH hosts from ~/.ssh/config"""
        ssh_config_path = os.path.expanduser('~/.ssh/config')
        hosts = []
        
        if not os.path.exists(ssh_config_path):
            return hosts
        
        try:
            with open(ssh_config_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('Host ') and not '*' in line:
                        host = line.split('Host ')[1].strip()
                        hosts.append(host)
        except Exception:
            pass
        
        return hosts
    
    @staticmethod
    def open_remote_directory(hostname: str, username: str, port: int,
                              remote_path: str, new_window: bool = False, *,
                              host_alias: Optional[str] = None,
                              workspace: bool = False) -> Tuple[bool, str]:
        """Open an absolute POSIX remote path as a folder or workspace."""
        host = f"[{hostname}]" if ":" in hostname else hostname
        ssh_target = host_alias or (f"{username}@{host}:{port}" if port != 22 else f"{username}@{host}")
        authority = quote(f"ssh-remote+{ssh_target}", safe="+@:[]")
        uri = f"vscode-remote://{authority}{quote(remote_path, safe='/')}"
        args = ["--file-uri" if workspace else "--folder-uri", uri]
        if new_window:
            args.insert(0, "--new-window")

        try:
            result = VSCodeRemote._run_cli("--list-extensions")
            if result.returncode:
                return False, result.stderr.strip() or "Could not query VS Code extensions."
            if "ms-vscode-remote.remote-ssh" not in result.stdout.lower().splitlines():
                return False, "Install the Remote - SSH extension in VS Code."
            result = VSCodeRemote._run_cli(*args)
            if result.returncode:
                return False, result.stderr.strip() or "VS Code did not accept the remote path."
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, str(error)

        return True, f"Opening {remote_path} on {ssh_target} in VS Code."

    @staticmethod
    def add_ssh_host_to_config(hostname: str, username: str, port: int = 22, 
                               key_file: Optional[str] = None, 
                               alias: Optional[str] = None) -> Tuple[bool, str]:
        """
        Add SSH host configuration to ~/.ssh/config
        
        Args:
            hostname: SSH hostname
            username: SSH username
            port: SSH port
            key_file: Path to private key file
            alias: Host alias (optional)
        
        Returns:
            Tuple of (success, message)
        """
        ssh_config_path = os.path.expanduser('~/.ssh/config')
        ssh_dir = os.path.dirname(ssh_config_path)
        
        # Create .ssh directory if it doesn't exist
        if not os.path.exists(ssh_dir):
            try:
                os.makedirs(ssh_dir, mode=0o700)
            except Exception as e:
                return False, f"Failed to create .ssh directory: {str(e)}"
        
        # Determine host alias
        host_alias = alias or f"{username}@{hostname}"
        
        # Build configuration entry
        config_entry = f"\n# Added by ssh-dir-browser\n"
        config_entry += f"Host {host_alias}\n"
        config_entry += f"    HostName {hostname}\n"
        config_entry += f"    User {username}\n"
        if port != 22:
            config_entry += f"    Port {port}\n"
        if key_file:
            config_entry += f"    IdentityFile {key_file}\n"
        config_entry += "\n"
        
        try:
            # Check if host already exists
            if os.path.exists(ssh_config_path):
                with open(ssh_config_path, 'r') as f:
                    content = f.read()
                    if f"Host {host_alias}" in content:
                        return False, f"Host '{host_alias}' already exists in SSH config"
            
            # Append configuration
            with open(ssh_config_path, 'a') as f:
                f.write(config_entry)
            
            return True, f"Added '{host_alias}' to SSH config"
            
        except Exception as e:
            return False, f"Failed to update SSH config: {str(e)}"


def main():
    """Test VS Code integration"""
    print("VS Code Remote Integration Test")
    print("=" * 50)
    
    print(f"VS Code installed: {VSCodeRemote.is_vscode_installed()}")
    print(f"Remote-SSH installed: {VSCodeRemote.is_remote_ssh_installed()}")
    
    hosts = VSCodeRemote.get_ssh_config_hosts()
    print(f"\nConfigured SSH hosts: {len(hosts)}")
    for host in hosts[:5]:  # Show first 5
        print(f"  - {host}")
    
    if len(hosts) > 5:
        print(f"  ... and {len(hosts) - 5} more")


if __name__ == "__main__":
    main()

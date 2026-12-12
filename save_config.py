#!/usr/bin/env python3
"""
Interactive SSH Configuration Manager
Easily save and manage frequently used SSH connections
"""

import argparse
import os
import sys

from config_manager import ConfigManager


def print_header(text):
    print("\n" + "=" * 60)
    print(f"  {text}")
    print("=" * 60 + "\n")


def add_host_interactive():
    """Interactive host addition"""
    print_header("Add New SSH Host Configuration")
    
    config = ConfigManager()
    
    # Get host details
    print("Enter the SSH connection details:\n")
    
    name = input("Host nickname (e.g., 'my-ec2', 'production'): ").strip()
    if not name:
        print("❌ Name is required")
        return False
    
    # Check if already exists
    existing = config.get_host(name)
    if existing:
        print(f"\n⚠️  Host '{name}' already exists!")
        print(f"   Current config: {existing['username']}@{existing['hostname']}")
        overwrite = input("   Overwrite? (yes/no): ").strip().lower()
        if overwrite != 'yes':
            print("Cancelled.")
            return False
    
    hostname = input("Hostname or IP (e.g., 'example.com', '1.2.3.4'): ").strip()
    if not hostname:
        print("❌ Hostname is required")
        return False
    
    username = input("Username (e.g., 'ubuntu', 'ec2-user', 'root'): ").strip()
    if not username:
        print("❌ Username is required")
        return False
    
    port_input = input("Port (default: 22): ").strip()
    try:
        port = int(port_input) if port_input else 22
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print("Port must be between 1 and 65535.")
        return False
    
    key_file = input("Path to SSH key file (optional, press Enter to skip): ").strip()
    if key_file:
        key_file = os.path.expanduser(key_file)
        if not os.path.exists(key_file):
            print(f"⚠️  Warning: Key file not found: {key_file}")
            proceed = input("   Save anyway? (yes/no): ").strip().lower()
            if proceed != 'yes':
                return False
    else:
        key_file = None
    
    default_path = input("Default starting directory (optional, press Enter to skip): ").strip()
    vscode_host = input("VS Code SSH config alias (optional, press Enter to skip): ").strip()
    
    # Confirm
    print("\n" + "-" * 60)
    print("Configuration Summary:")
    print("-" * 60)
    print(f"  Name:         {name}")
    print(f"  Connection:   {username}@{hostname}:{port}")
    if key_file:
        print(f"  Key file:     {key_file}")
    if default_path:
        print(f"  Start path:   {default_path}")
    if vscode_host:
        print(f"  VS Code alias: {vscode_host}")
    print("-" * 60)
    
    confirm = input("\nSave this configuration? (yes/no): ").strip().lower()
    if confirm == 'yes':
        success = config.add_host(
            name=name,
            hostname=hostname,
            username=username,
            port=port,
            key_file=key_file,
            default_path=default_path,
            vscode_host=vscode_host,
            replace=existing is not None,
        )
        
        if success:
            print(f"\n✅ Configuration '{name}' saved successfully!")
            print(f"\nYou can now connect with:")
            print(f"  ssh-browse {name}")
            return True
        else:
            print("\n❌ Failed to save configuration")
            return False
    else:
        print("Cancelled.")
        return False


def list_hosts():
    """List all saved hosts"""
    print_header("Saved SSH Host Configurations")
    
    config = ConfigManager()
    hosts = config.get_hosts()
    
    if not hosts:
        print("No saved configurations found.\n")
        print("💡 Add one with: ssh-browse-config add")
        return
    
    print(f"Found {len(hosts)} saved configuration(s):\n")
    
    for i, host in enumerate(hosts, 1):
        print(f"{i}. {host['name']}")
        print(f"   Connection: {host['username']}@{host['hostname']}:{host.get('port', 22)}")
        if 'key_file' in host:
            print(f"   Key file:   {host['key_file']}")
        if 'default_path' in host:
            print(f"   Start path: {host['default_path']}")
        if 'last_path' in host:
            print(f"   Last used:  {host['last_path']}")
        if 'vscode_host' in host:
            print(f"   VS Code alias: {host['vscode_host']}")
        print()
    
    print("Connect with: ssh-browse <name>")
    print(f"Config file: {config.config_path}\n")


def remove_host_interactive():
    """Interactive host removal"""
    print_header("Remove SSH Host Configuration")
    
    config = ConfigManager()
    hosts = config.get_hosts()
    
    if not hosts:
        print("No saved configurations found.\n")
        return
    
    print("Saved configurations:\n")
    for i, host in enumerate(hosts, 1):
        print(f"{i}. {host['name']} ({host['username']}@{host['hostname']})")
    
    print()
    choice = input("Enter name or number to remove (or 'cancel'): ").strip()
    
    if choice.lower() == 'cancel':
        print("Cancelled.")
        return
    
    # Try as number first
    host_to_remove = None
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(hosts):
            host_to_remove = hosts[idx]['name']
    except ValueError:
        host_to_remove = choice
    
    if host_to_remove:
        confirm = input(f"Remove '{host_to_remove}'? (yes/no): ").strip().lower()
        if confirm == 'yes':
            if config.remove_host(host_to_remove):
                print(f"✅ Removed '{host_to_remove}'")
            else:
                print(f"❌ Host '{host_to_remove}' not found")
        else:
            print("Cancelled.")


def quick_add_from_command():
    """Save a host from command line arguments."""
    parser = argparse.ArgumentParser(prog="ssh-browse-config quick")
    parser.add_argument("name", help="Name for the saved connection")
    parser.add_argument("host", help="user@hostname")
    parser.add_argument("-i", "--identity", help="SSH private key file")
    parser.add_argument("-p", "--port", type=int, default=22, help="SSH port (default: 22)")
    parser.add_argument("--path", help="Default remote directory")
    parser.add_argument("--vscode-host", help="SSH config alias to use when opening VS Code")
    args = parser.parse_args(sys.argv[2:])
    username, separator, hostname = args.host.rpartition("@")
    if not separator or not username or not hostname:
        parser.error("enter a host in the form user@hostname")
    if not 1 <= args.port <= 65535:
        parser.error("SSH port must be between 1 and 65535")

    config = ConfigManager()
    key_file = os.path.expanduser(args.identity) if args.identity else None
    if config.add_host(args.name, hostname, username, args.port, key_file, args.path,
                       vscode_host=args.vscode_host):
        print(f"Saved {args.name!r}. Connect with ssh-browse {args.name}")
        return 0
    return 1


def show_help():
    """Show help message"""
    print("""
SSH Directory Browser - Configuration Manager
==============================================

USAGE:
  ssh-browse-config [command]

COMMANDS:
  add, a              Add new host configuration (interactive)
  list, ls, l         List all saved configurations
  remove, rm, r       Remove a host configuration
  quick <name> ...    Quick add from command line (use quick --help for options)
  help, h             Show this help message

EXAMPLES:

1. Interactive mode (recommended for first time):
   ssh-browse-config add

2. Quick add from command line:
   ssh-browse-config quick myec2 ubuntu@ec2-1-2-3-4.compute.amazonaws.com -i ~/aws-key.pem

3. List all saved hosts:
   ssh-browse-config list

4. Remove a host:
   ssh-browse-config remove

5. After saving, connect with:
   ssh-browse myec2

CONFIGURATION FILE:
  Location: ~/.ssh-dir-browser.json
  Format:   JSON

DIRECT EDITING:
  You can also edit the config file directly:
  nano ~/.ssh-dir-browser.json

  Example format:
  {
    "version": "1.0",
    "hosts": [
      {
        "name": "myserver",
        "hostname": "example.com",
        "username": "user",
        "port": 22,
        "key_file": "~/.ssh/id_rsa",
        "default_path": "/var/www"
      }
    ]
  }
""")


def main():
    """Main entry point"""
    if len(sys.argv) < 2:
        # Interactive mode by default
        while True:
            print("\n" + "=" * 60)
            print("  SSH Directory Browser - Configuration Manager")
            print("=" * 60)
            print("\n1. Add new host")
            print("2. List saved hosts")
            print("3. Remove host")
            print("4. Exit")
            
            choice = input("\nSelect option (1-4): ").strip()
            
            if choice == '1':
                add_host_interactive()
            elif choice == '2':
                list_hosts()
            elif choice == '3':
                remove_host_interactive()
            elif choice == '4':
                print("\nGoodbye!")
                break
            else:
                print("Invalid option")
        return
    
    command = sys.argv[1].lower()
    
    if command in ['add', 'a']:
        return 0 if add_host_interactive() else 1
    elif command in ['list', 'ls', 'l']:
        list_hosts()
    elif command in ['remove', 'rm', 'r']:
        remove_host_interactive()
    elif command == 'quick':
        return quick_add_from_command()
    elif command in ['help', 'h', '--help', '-h']:
        show_help()
    else:
        print(f"Unknown command: {command}")
        print("Run 'ssh-browse-config help' for usage information")
        return 2


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
SSH Host Selector
Select from saved SSH hosts and launch the directory browser
"""

import argparse
import sys
from contextlib import suppress
from typing import Dict
from config_manager import ConfigManager
from ssh_dir_browser import curses, run_browser, terminal_help


class HostSelector:
    """Interactive host selection UI"""
    
    def __init__(self, config_manager: ConfigManager):
        self.config_manager = config_manager
        self.hosts = config_manager.get_hosts()
        self.selected_index = 0
        self.scroll_offset = 0
    
    def draw_ui(self, stdscr):
        """Draw the host selection UI"""
        stdscr.clear()
        height, width = stdscr.getmaxyx()
        
        if height < 8 or width < 20:
            with suppress(curses.error):
                stdscr.addstr(0, 0, "Enlarge the terminal."[:max(0, width - 1)])
            stdscr.refresh()
            return

        # Header
        header = "SSH Directory Browser - Select Host"
        stdscr.addstr(0, 0, header[:width-1], curses.A_REVERSE | curses.A_BOLD)
        
        # Info line
        if not self.hosts:
            info = "No saved hosts. Press 'n' to add a new host or 'q' to quit."
            stdscr.addstr(2, 2, info[:width-3])
        else:
            info = f"Select a host to connect ({len(self.hosts)} available)"
            stdscr.addstr(2, 2, info[:width-3], curses.A_DIM)
        
        # Help line
        help_text = "Arrows: Move | Enter: Connect | 'n': New host | 'd': Delete | 'q': Quit"
        stdscr.addstr(3, 0, help_text[:width-1], curses.A_DIM)
        
        # Separator
        stdscr.addstr(4, 0, "-" * (width-1))
        
        # Host list
        if self.hosts:
            display_height = height - 7
            
            # Calculate visible range
            if self.selected_index < self.scroll_offset:
                self.scroll_offset = self.selected_index
            elif self.selected_index >= self.scroll_offset + display_height:
                self.scroll_offset = self.selected_index - display_height + 1
            
            # Display hosts
            for i in range(self.scroll_offset, min(len(self.hosts), self.scroll_offset + display_height)):
                y = 5 + i - self.scroll_offset
                host = self.hosts[i]
                
                # Format display
                name = host['name']
                connection = f"{host['username']}@{host['hostname']}:{host.get('port', 22)}"
                display = f"  {name:20} - {connection}"
                
                # Add default path if exists
                if 'default_path' in host:
                    display += f" ({host['default_path']})"
                
                # Highlight selected
                attr = curses.A_REVERSE if i == self.selected_index else curses.A_NORMAL
                
                try:
                    stdscr.addstr(y, 0, display[:width-1], attr)
                except curses.error:
                    pass
        
        # Status bar
        status_y = height - 2
        stdscr.addstr(status_y, 0, "-" * (width-1))
        status = f"Hosts: {len(self.hosts)} | Selected: {self.selected_index + 1}/{len(self.hosts)}" if self.hosts else "No hosts configured"
        stdscr.addstr(status_y + 1, 0, status[:width-1])
        
        stdscr.refresh()
    
    def run(self, stdscr):
        """Main event loop"""
        with suppress(curses.error):
            curses.curs_set(0)
        stdscr.keypad(True)
        
        while True:
            self.draw_ui(stdscr)
            key = stdscr.getch()
            
            if key == ord('q') or key == ord('Q'):
                return None
            elif key == curses.KEY_UP:
                if self.selected_index > 0:
                    self.selected_index -= 1
            elif key == curses.KEY_DOWN:
                if self.selected_index < len(self.hosts) - 1:
                    self.selected_index += 1
            elif key in (10, 13, curses.KEY_ENTER):
                if self.hosts and self.selected_index < len(self.hosts):
                    return self.hosts[self.selected_index]
            elif key == ord('n') or key == ord('N'):
                # Add new host (exit to command line for this)
                return 'NEW_HOST'
            elif key == ord('d') or key == ord('D'):
                # Delete selected host
                if self.hosts and self.selected_index < len(self.hosts):
                    host = self.hosts[self.selected_index]
                    self.config_manager.remove_host(host['name'])
                    self.hosts = self.config_manager.get_hosts()
                    if self.selected_index >= len(self.hosts) and self.selected_index > 0:
                        self.selected_index -= 1


def connect_to_host(host_config: Dict, args=None) -> bool:
    """Connect using a saved host and any explicitly supplied overrides."""
    start = host_config.get("default_path") or host_config.get("last_path") or "~"
    path = run_browser(
        hostname=host_config["hostname"],
        username=host_config["username"],
        port=(args.port if args else None) or host_config.get("port", 22),
        key_file=(args.identity if args else None) or host_config.get("key_file"),
        start_path=(args.start_path if args else None) or start,
        use_password=args.password if args else False,
        vscode_host=(args.vscode_host if args else None) or host_config.get("vscode_host"),
    )
    if path is None:
        return False
    config = ConfigManager()
    if config.get_preference("save_last_path", True):
        config.update_host_last_path(host_config["name"], path)
    return True


def main(argv=None):
    """Select a saved host or connect to one by name."""
    parser = argparse.ArgumentParser(description="SSH Host Selector")
    parser.add_argument("host_name", nargs="?", help="Saved host name to connect to directly")
    args = parser.parse_args(argv)
    if curses is None:
        print(terminal_help(), file=sys.stderr)
        return 1

    config = ConfigManager()
    if args.host_name:
        host = config.get_host(args.host_name)
        if host is None:
            parser.error(f"saved host {args.host_name!r} was not found")
        return 0 if connect_to_host(host) else 1

    if not config.get_hosts():
        print(f"No saved hosts in {config.config_path}")
        print("Connect directly with ssh-browse user@hostname, or add a host with ssh-browse-config add.")
        return 0

    selected = curses.wrapper(HostSelector(config).run)
    if selected is None:
        return 0
    if selected == "NEW_HOST":
        print("Add a host with ssh-browse-config add.")
        return 0
    return 0 if connect_to_host(selected) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)

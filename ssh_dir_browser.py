#!/usr/bin/env python3
"""Browse remote directories over SSH and open them in VS Code."""

import argparse
import posixpath
import stat
import sys
from contextlib import suppress
from typing import List, Optional, Tuple

from vscode_integration import VSCodeRemote

try:
    import curses
except ImportError:
    curses = None


def terminal_help():
    if sys.platform == "win32":
        return "Install or upgrade ssh-to-code with pipx on a supported Windows Python."
    return "Use a Python installation with curses and run the command in a terminal."


class DirectoryBrowser:
    """Interactive terminal-based browser for POSIX remote paths."""

    def __init__(self, ssh_handler, start_path: str = "/", vscode_host: Optional[str] = None):
        self.ssh_handler = ssh_handler
        self.current_path = start_path
        self.vscode_host = vscode_host
        self.selected_index = 0
        self.scroll_offset = 0
        self.items: List[Tuple[str, str]] = []
        self.status_message = ""

    def get_directory_contents(self, path=None) -> List[Tuple[str, str]]:
        """List visible files with their SFTP types and include a parent entry."""
        path = self.current_path if path is None else path
        entries = self.ssh_handler.open_sftp().listdir_attr(path)
        items = [("..", "dir")] if path != "/" else []
        for entry in sorted(entries, key=lambda entry: (entry.filename.casefold(), entry.filename)):
            name = entry.filename
            if name.startswith("."):
                continue
            mode = entry.st_mode or 0
            if stat.S_ISDIR(mode):
                item_type = "dir"
            elif stat.S_ISLNK(mode):
                item_type = "link"
            elif stat.S_ISREG(mode) and mode & 0o111:
                item_type = "exec"
            else:
                item_type = "file"
            items.append((name, item_type))
        return items

    def load_directory(self, path, status="", reset=True):
        try:
            items = self.get_directory_contents(path)
        except (OSError, EOFError) as error:
            self.status_message = f"Cannot list {path}: {error}"
            return False

        self.current_path = path
        self.items = items
        self.status_message = status
        if reset:
            self.selected_index = 0
            self.scroll_offset = 0
        else:
            self.selected_index = max(0, min(self.selected_index, len(items) - 1))
        return True

    def navigate_to(self, item_name: str):
        """Change directories only after the new directory has loaded."""
        if item_name == "..":
            path = posixpath.dirname(self.current_path) or "/"
        else:
            path = posixpath.join(self.current_path, item_name)
        self.load_directory(path)

    def create_folder(self, stdscr) -> Optional[str]:
        """Read a folder name and create it on the remote server."""
        height, width = stdscr.getmaxyx()
        if height < 7 or width < 28:
            return "Enlarge the terminal to create a folder."

        window_width = min(64, width - 4)
        input_win = curses.newwin(5, window_width, height // 2 - 2, (width - window_width) // 2)
        input_win.keypad(True)
        input_win.box()
        input_win.addstr(1, 2, "Create New Folder", curses.A_BOLD)
        input_win.addstr(2, 2, "Name: ")
        input_win.refresh()

        with suppress(curses.error):
            curses.curs_set(1)
        curses.echo()
        try:
            folder_name = input_win.getstr(2, 8, window_width - 10).decode("utf-8").strip()
        except (curses.error, UnicodeError):
            return "Could not read the folder name."
        finally:
            curses.noecho()
            with suppress(curses.error):
                curses.curs_set(0)

        if not folder_name or folder_name == "\x1b":
            return None
        return self.make_folder(folder_name)

    def make_folder(self, name):
        if name in {".", ".."} or "/" in name or not name.isprintable():
            return "Enter a valid folder name without slashes or control characters."
        try:
            self.ssh_handler.open_sftp().mkdir(posixpath.join(self.current_path, name))
        except (OSError, EOFError) as error:
            return f"Cannot create folder {name}: {error}"
        return f"Created folder: {name}"

    def open_in_vscode(self):
        """Open the current directory or the selected workspace."""
        path = self.current_path
        workspace = False
        if 0 <= self.selected_index < len(self.items):
            name, kind = self.items[self.selected_index]
            if kind != "dir" and name.endswith(".code-workspace"):
                path = posixpath.join(path, name)
                workspace = True

        return VSCodeRemote.open_remote_directory(
            self.ssh_handler.hostname, self.ssh_handler.username, self.ssh_handler.port,
            path, host_alias=self.vscode_host, workspace=workspace,
        )

    def draw_ui(self, stdscr):
        """Draw the terminal UI with labels that fit Windows and Unix terminals."""
        stdscr.erase()
        height, width = stdscr.getmaxyx()

        def write(row, column, value, attr=0):
            if row >= height or column >= width - 1:
                return
            value = "".join(char if char.isprintable() else "?" for char in value)
            with suppress(curses.error):
                stdscr.addstr(row, column, value[:width - column - 1], attr)

        if height < 7 or width < 20:
            write(0, 0, "Enlarge the terminal.")
            stdscr.refresh()
            return

        header = f"SSH Directory Browser - {self.ssh_handler.username}@{self.ssh_handler.hostname}"
        write(0, 0, header, curses.A_REVERSE)
        write(1, 0, f"Path: {self.current_path}", curses.A_BOLD)
        write(2, 0, "Arrows: Move | Enter: Open | o: VS Code | n: New folder | h: Home | r: Refresh | q: Quit")
        write(3, 0, "-" * (width - 1))

        display_height = height - 6
        self.scroll_offset = max(0, min(self.scroll_offset, self.selected_index))
        if self.selected_index >= self.scroll_offset + display_height:
            self.scroll_offset = self.selected_index - display_height + 1

        suffixes = {"dir": "/", "exec": "*", "link": "@", "file": ""}
        for index in range(self.scroll_offset, min(len(self.items), self.scroll_offset + display_height)):
            name, item_type = self.items[index]
            attr = curses.A_BOLD if item_type == "dir" else curses.A_NORMAL
            if index == self.selected_index:
                attr |= curses.A_REVERSE
            write(4 + index - self.scroll_offset, 2, name + suffixes[item_type], attr)

        write(height - 2, 0, "-" * (width - 1))
        count = len(self.items)
        selected = self.selected_index + 1 if count else 0
        write(height - 1, 0, self.status_message or f"Items: {count} | Selected: {selected}/{count}")
        stdscr.refresh()

    def run(self, stdscr):
        """Process terminal input until the user quits or launches VS Code."""
        with suppress(curses.error):
            curses.curs_set(0)
        stdscr.keypad(True)

        sftp = self.ssh_handler.open_sftp()
        start_path = self.current_path
        if start_path == "~":
            start_path = "."
        elif start_path.startswith("~/"):
            start_path = posixpath.join(sftp.normalize("."), start_path[2:].lstrip("/"))
        self.current_path = sftp.normalize(start_path)
        self.load_directory(self.current_path)
        while True:
            self.draw_ui(stdscr)
            key = stdscr.getch()
            if key in (ord("q"), ord("Q")):
                return
            if key == curses.KEY_UP and self.selected_index > 0:
                self.selected_index -= 1
                self.status_message = ""
            elif key == curses.KEY_DOWN and self.selected_index + 1 < len(self.items):
                self.selected_index += 1
                self.status_message = ""
            elif key in (10, 13, curses.KEY_ENTER) and self.items:
                name, item_type = self.items[self.selected_index]
                if item_type == "dir":
                    self.navigate_to(name)
                elif name.endswith(".code-workspace"):
                    self.status_message = f"Press o to open {name} in VS Code."
                else:
                    self.status_message = f"{name} is not a directory."
            elif key in (ord("o"), ord("O")):
                success, self.status_message = self.open_in_vscode()
                if success:
                    self.draw_ui(stdscr)
                    return
            elif key in (ord("h"), ord("H")):
                try:
                    self.load_directory(sftp.normalize("."))
                except (OSError, EOFError) as error:
                    self.status_message = f"Cannot open the remote home directory: {error}"
            elif key in (ord("r"), ord("R")):
                self.load_directory(self.current_path, "Refreshed.", reset=False)
            elif key in (ord("n"), ord("N")):
                result = self.create_folder(stdscr)
                self.load_directory(self.current_path, result or "Folder creation cancelled.", reset=False)


def run_browser(hostname, username, port=22, key_file=None, start_path="~",
                use_password=False, vscode_host=None):
    from ssh_handler import SSHHandler

    ssh = SSHHandler(hostname, username, port, key_filename=key_file, use_password=use_password)
    print(f"Connecting to {username}@{hostname}:{port}...")
    try:
        if not ssh.connect():
            return None
        browser = DirectoryBrowser(ssh, start_path, vscode_host)
        curses.wrapper(browser.run)
        print("\nDisconnected.")
        return browser.current_path
    finally:
        ssh.disconnect()


def doctor():
    terminal_ready = curses is not None
    code_ready = VSCodeRemote.is_vscode_installed()
    remote_ready = code_ready and VSCodeRemote.is_remote_ssh_installed()
    print("Terminal (curses):", "OK" if terminal_ready else terminal_help())
    print("VS Code CLI:", "OK" if code_ready else "Unavailable. Install VS Code and put code on PATH.")
    print("Remote - SSH:", "OK" if remote_ready else "Install ms-vscode-remote.remote-ssh in VS Code.")
    return 0 if terminal_ready and code_ready and remote_ready else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Browse SSH directories and open them in VS Code.")
    parser.add_argument("host", nargs="?", help="user@hostname or the name of a saved host")
    parser.add_argument("-p", "--port", type=int, help="SSH port (default: 22)")
    parser.add_argument("-i", "--identity", help="SSH private key file")
    parser.add_argument("--start-path", help="Remote starting directory (default: home)")
    parser.add_argument("--password", action="store_true", help="Prompt for SSH password authentication")
    parser.add_argument("--vscode-host", help="SSH config alias to use when opening VS Code")
    parser.add_argument("--doctor", action="store_true", help="Check curses, VS Code and Remote - SSH")
    args = parser.parse_args(argv)

    if args.doctor:
        return doctor()
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("SSH port must be between 1 and 65535")
    if curses is None:
        print(terminal_help(), file=sys.stderr)
        return 1

    try:
        if not args.host:
            from host_selector import main as select_host

            if args.port is not None or args.identity or args.start_path or args.password or args.vscode_host:
                parser.error("connection options require a host")
            return select_host([])
        if "@" not in args.host:
            from config_manager import ConfigManager
            from host_selector import connect_to_host

            host = ConfigManager().get_host(args.host)
            if host is None:
                parser.error(f"saved host {args.host!r} was not found")
            return 0 if connect_to_host(host, args) else 1

        username, hostname = args.host.rsplit("@", 1)
        hostname = hostname.removeprefix("[").removesuffix("]")
        if not username or not hostname or any(char.isspace() for char in username + hostname):
            parser.error("enter a host in the form user@hostname")
        path = run_browser(hostname, username, args.port or 22, args.identity,
                           args.start_path or "~", args.password, args.vscode_host)
        return 0 if path is not None else 1
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

# SSH Directory Browser

A terminal-based directory browser that lets you SSH into a remote server, navigate through directories interactively, and open selected directories or `.code-workspace` files directly in VS Code using the Remote-SSH extension.

![Terminal UI](https://img.shields.io/badge/Terminal-Based-blue)
![Python](https://img.shields.io/badge/Python-3.11%2B-green)
![VS Code](https://img.shields.io/badge/VS%20Code-Remote--SSH-purple)


## Features

- 🚀 **Interactive Terminal UI** - Browse remote directories with an intuitive curses-based interface
- 🔐 **Secure SSH Connection** - Support for key-based and password authentication
- 📂 **Visual File Browser** - Clear indicators for directories, files, executables, and symlinks
- 💻 **VS Code Integration** - Open any remote directory directly in VS Code with one keystroke
- 🧩 **Workspace File Support** - Open remote `.code-workspace` files directly in VS Code
- ⚙️ **Configuration Management** - Save frequently used SSH hosts for quick access
- 🎨 **Keyboard Navigation** - Fast and efficient navigation using arrow keys

## Requirements

- Python 3.11 or newer. The test matrix covers Python 3.11–3.14 on macOS, Ubuntu, and Windows x64.
- An SSH account on a Unix-like server with SFTP enabled.
- VS Code with the [Remote - SSH extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-ssh) and an OpenSSH client to open remote folders and workspaces in the editor.

## Installation

### Windows 11 (PowerShell)

Install 64-bit Python 3.14 and VS Code. Open PowerShell in Windows Terminal and run:

```powershell
py -3.14 -m pip install --user pipx
py -3.14 -m pipx ensurepath
```

Open a new terminal, then run:

```powershell
pipx install --python 3.14 ssh-to-code
code --install-extension ms-vscode-remote.remote-ssh
ssh-browse --doctor
```

### macOS and Linux

Install `pipx` with `brew install pipx` on macOS or `sudo apt install pipx` on Ubuntu. Run `pipx ensurepath`, then open a new terminal.

```sh
pipx install ssh-to-code
code --install-extension ms-vscode-remote.remote-ssh
ssh-browse --doctor
```

On macOS, use **Shell Command: Install 'code' command in PATH** in the VS Code Command Palette if the CLI is missing.

### Install from a source checkout

Use `pipx install --editable .` from the repository root, or run `python -m pip install -e .` inside an active virtual environment.

## Quick Start

Before the first connection, verify your server's SSH fingerprint with its administrator. Connect with OpenSSH once to save the verified key to `~/.ssh/known_hosts`. For example, from PowerShell:

```powershell
ssh dev@dev.example.com
ssh-browse dev@dev.example.com --start-path "/srv/My Project"
```

For non-default ports, use the same port on both commands. If a server key has changed, verify the new fingerprint before updating `known_hosts`.

### Basic Usage

Connect to a remote server and start browsing:

```bash
# Installed from PyPI or pip install -e .
ssh-browse user@hostname

# If running directly from source without install:
python ssh_dir_browser.py user@hostname
```

### With Custom Port

```bash
ssh-browse user@hostname -p 2222
```

### With SSH Key

```bash
ssh-browse user@hostname -i ~/.ssh/my_key
```

### Start in Specific Directory

```bash
ssh-browse user@hostname --start-path /var/www
```

### Password Authentication

```bash
ssh-browse user@hostname --password
```

### AWS EC2 Example

```bash
ssh-browse ubuntu@ec2-12-34-56-78.compute.amazonaws.com -i ~/Downloads/aws-key.pem
```

## Usage

### Keyboard Controls

| Key | Action |
|-----|--------|
| `↑` / `↓` | Navigate up/down |
| `Enter` | Open directory |
| `o` | Open current directory, or selected `.code-workspace` file, in VS Code |
| `n` | Create new folder |
| `h` | Go to home directory |
| `r` | Refresh directory listing |
| `q` | Quit |

### Navigation

1. Use arrow keys to move through the directory listing
2. Press `Enter` to enter a directory
3. Select `..` to go to parent directory
4. Press `n` to create a new folder in the current directory
5. Press `r` to refresh the directory contents
6. Press `o` to open the current directory in VS Code
7. Select a `.code-workspace` file and press `o` to open that workspace in VS Code

### VS Code Integration

When you press `o`, the application will:
1. Open VS Code
2. Connect to the remote server via Remote-SSH
3. Open the current directory, or the selected `.code-workspace` file
4. Exit the browser

Make sure you have:
- VS Code installed with the `code` command in your PATH
- Remote-SSH extension installed in VS Code
- A working OpenSSH connection from the machine running VS Code

VS Code authenticates separately from the browser. If VS Code needs a custom key, port, or other SSH options, add an alias to your OpenSSH config (`$HOME/.ssh/config` on Windows and `~/.ssh/config` on macOS/Linux). For example:

```sshconfig
Host dev-editor
    HostName dev.example.com
    User dev
    Port 2222
    IdentityFile "~/.ssh/dev key"
```

After verifying and saving the server's key with `ssh dev-editor`, use the same settings in the browser and pass the alias to VS Code:

```powershell
ssh-browse dev@dev.example.com -p 2222 -i "$HOME/.ssh/dev key" --vscode-host dev-editor
```

When saving a host with `ssh-browse-config add`, enter the alias at the VS Code prompt. You can also set `"vscode_host": "dev-editor"` in an existing saved host's JSON entry.

### Authentication Methods

The tool supports multiple authentication methods:

1. **Unencrypted SSH Keys**: Automatic authentication
2. **Encrypted SSH Keys**: Will prompt for passphrase (3 attempts)
3. **Password Authentication**: Use `--password` flag
4. **SSH Agent**: Automatically uses keys from ssh-agent

**See [AUTH_GUIDE.md](AUTH_GUIDE.md) for detailed authentication instructions**, including:
- How to handle encrypted PEM files
- What to do when you don't have the passphrase
- Using SSH agent for convenience
- Troubleshooting authentication issues
- Cloud provider specific examples (AWS, DigitalOcean, etc.)

## Configuration

### Saving SSH Hosts

Use `ssh-browse-config add` to save a host, `ssh-browse myserver` to connect to it, or `ssh-browse` to display the saved-host selector.

You can also save hosts from Python:

```python
from config_manager import ConfigManager

config = ConfigManager()
config.add_host(
    name="myserver",
    hostname="example.com",
    username="myuser",
    port=22,
    key_file="~/.ssh/id_rsa",
    default_path="/var/www"
)
```

### Configuration File

The configuration is stored in `~/.ssh-dir-browser.json`:

```json
{
  "version": "1.0",
  "hosts": [
    {
      "name": "myserver",
      "hostname": "example.com",
      "username": "myuser",
      "port": 22,
      "key_file": "~/.ssh/id_rsa",
      "default_path": "/var/www"
    }
  ],
  "preferences": {
    "default_start_path": "~",
    "save_last_path": true
  }
}
```

## Project Structure

```
ssh-to-code/
├── ssh_dir_browser.py      # Main application with terminal UI
├── ssh_handler.py           # SSH connection management
├── vscode_integration.py    # VS Code Remote-SSH integration
├── config_manager.py        # Configuration file management
├── pyproject.toml            # Package and dependency metadata
├── config.json.example      # Example configuration
└── README.md               # This file
```

## Examples

### Example 1: Browse and Open Web Server Directory

```bash
./ssh_dir_browser.py webdev@myserver.com --start-path /var/www/html
```

Navigate to your project directory and press `o` to open it in VS Code.

### Example 2: Access Development Server with Custom Key

```bash
./ssh_dir_browser.py dev@staging.example.com -i ~/.ssh/staging_key -p 2222
```

### Example 3: Quick Access to Home Directory

```bash
./ssh_dir_browser.py user@server.com
# Press 'h' in the browser to go to home directory
# Navigate to desired folder
# Press 'o' to open in VS Code
```

## Troubleshooting

### VS Code setup

Run `ssh-browse --doctor` to check the Python terminal module, VS Code CLI, and Remote - SSH extension. On Windows, reopen PowerShell after installing VS Code so the updated `PATH` takes effect.

### SSH Connection Issues

- On macOS and Linux, check that your private key is readable only by your user: `chmod 600 ~/.ssh/id_rsa`.
- Test SSH connection manually: `ssh user@hostname`
- Check if SSH agent is running: `ssh-add -l`
- Add key to agent: `ssh-add ~/.ssh/id_rsa`

### Python Module Not Found

Install the required dependency:

```bash
pip install ssh-to-code
```

### Externally Managed Environment (Ubuntu/Debian)

If you see `externally-managed-environment`, use `pipx` instead of system `pip`:

```bash
sudo apt install -y pipx
pipx ensurepath
pipx install ssh-to-code
```

## Advanced Features

### Adding Custom SSH Config

The tool can automatically add SSH hosts to your `~/.ssh/config`:

```python
from vscode_integration import VSCodeRemote

VSCodeRemote.add_ssh_host_to_config(
    hostname="example.com",
    username="myuser",
    port=22,
    key_file="~/.ssh/id_rsa",
    alias="myserver"
)
```

### Programmatic Usage

You can use the components in your own scripts:

```python
from ssh_handler import SSHHandler
from ssh_dir_browser import DirectoryBrowser
import curses

# Connect to server
ssh = SSHHandler("example.com", "myuser", port=22)
if ssh.connect():
    try:
        browser = DirectoryBrowser(ssh, start_path="/var/www")
        curses.wrapper(browser.run)
    finally:
        ssh.disconnect()
```

## Contributing

Contributions are welcome! Feel free to:
- Report bugs
- Suggest features
- Submit pull requests

## License

This project is open source and available under the MIT License.

## Author

Created for seamless remote development workflow with VS Code.

## Roadmap

- [ ] Support for bookmarking favorite directories
- [ ] Search functionality within directories
- [ ] File preview support
- [ ] Support for multiple simultaneous SSH connections
- [ ] Fuzzy search for quick navigation
- [ ] Integration with other editors (Neovim, Sublime Text, etc.)

## Acknowledgments

- Built with [Paramiko](https://www.paramiko.org/) for SSH connectivity
- Uses Python's [curses](https://docs.python.org/3/library/curses.html) for terminal UI
- Integrates with [VS Code Remote-SSH](https://code.visualstudio.com/docs/remote/ssh)

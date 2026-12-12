import io
import posixpath
import socket
import subprocess
import tempfile
import threading
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch

import paramiko

import save_config
import ssh_dir_browser
from config_manager import ConfigManager
from ssh_dir_browser import DirectoryBrowser
from ssh_handler import SSHHandler
from vscode_integration import VSCodeRemote


class BrowserTests(unittest.TestCase):
    def test_empty_directory_and_failed_navigation(self):
        sftp = SimpleNamespace(listdir_attr=lambda path: [])
        browser = DirectoryBrowser(SimpleNamespace(open_sftp=lambda: sftp), "/srv/project")
        self.assertTrue(browser.load_directory("/srv/project"))
        self.assertEqual(browser.items, [("..", "dir")])

        def inaccessible(path):
            raise PermissionError(path)

        sftp.listdir_attr = inaccessible
        browser.navigate_to("..")
        self.assertEqual(browser.current_path, "/srv/project")
        self.assertEqual(browser.items, [("..", "dir")])
        self.assertIn("Cannot list /srv", browser.status_message)

    def test_vscode_folder_and_workspace_arguments(self):
        handler = SimpleNamespace(hostname="example.test", username="dev", port=2222)
        browser = DirectoryBrowser(handler, "/srv/My Projects")
        extensions = subprocess.CompletedProcess([], 0, "ms-vscode-remote.remote-ssh\n", "")
        launched = subprocess.CompletedProcess([], 0, "", "")
        with patch.object(VSCodeRemote, "_run_cli", side_effect=[extensions, launched]) as run:
            self.assertTrue(browser.open_in_vscode()[0])
        run.assert_called_with("--folder-uri", "vscode-remote://ssh-remote+dev@example.test:2222/srv/My%20Projects")

        browser.vscode_host = "dev-editor"
        browser.items = [("User's #1.code-workspace", "file")]
        with patch.object(VSCodeRemote, "_run_cli", side_effect=[extensions, launched]) as run:
            self.assertTrue(browser.open_in_vscode()[0])
        run.assert_called_with(
            "--file-uri", "vscode-remote://ssh-remote+dev-editor/srv/My%20Projects/User%27s%20%231.code-workspace"
        )

    def test_windows_cli_uses_executable_and_node_script(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "VS Code"
            wrapper = root / "bin" / "code.cmd"
            cli = root / "resources" / "app" / "out" / "cli.js"
            wrapper.parent.mkdir(parents=True)
            cli.parent.mkdir(parents=True)
            wrapper.touch()
            cli.touch()
            executable = root / "Code.exe"
            executable.touch()
            with patch("vscode_integration.sys.platform", "win32"), patch(
                "vscode_integration.shutil.which", side_effect=lambda name: str(wrapper) if name == "code.cmd" else None
            ), patch("vscode_integration.subprocess.run") as run:
                VSCodeRemote._run_cli("--version")
            self.assertEqual(run.call_args.args[0], [str(executable), str(cli), "--version"])
            self.assertEqual(run.call_args.kwargs["env"]["ELECTRON_RUN_AS_NODE"], "1")
            self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_windows_cli_uses_the_version_selected_by_the_shim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "Code.exe").touch()
            shim = root / "bin" / "code.cmd"
            shim.parent.mkdir()
            shim.write_text(
                r'"%~dp0..\Code.exe" "%~dp0..\c1c08d4bc3\resources\app\out\cli.js" %*',
                encoding="ascii",
            )
            legacy = root / "resources" / "app" / "out" / "cli.js"
            versioned = root / "c1c08d4bc3" / legacy.relative_to(root)
            for path in (legacy, versioned):
                path.parent.mkdir(parents=True)
                path.touch()

            with patch("vscode_integration.sys.platform", "win32"), patch(
                "vscode_integration.shutil.which", return_value=str(shim)
            ):
                command, _ = VSCodeRemote._cli()
            self.assertEqual(command[1], str(versioned))

    def test_doctor_exits_successfully_when_ready(self):
        with patch.object(VSCodeRemote, "is_vscode_installed", return_value=True), patch.object(
            VSCodeRemote, "is_remote_ssh_installed", return_value=True
        ), redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(ssh_dir_browser.main(["--doctor"]), 0)
        self.assertIn("Remote - SSH: OK", stdout.getvalue())

    def test_doctor_reports_missing_terminal_before_connecting(self):
        with patch.object(ssh_dir_browser, "curses", None), patch.object(
            VSCodeRemote, "is_vscode_installed", return_value=False
        ), redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(ssh_dir_browser.main(["--doctor"]), 1)
        self.assertIn("Terminal (curses):", stdout.getvalue())
        self.assertIn("VS Code CLI: Unavailable", stdout.getvalue())

    def test_saved_host_cli_forwards_connection_options(self):
        saved = {"name": "devbox", "hostname": "example.test", "username": "dev",
                 "key_file": "~/old_key", "default_path": "/srv", "vscode_host": "dev-editor"}
        with patch("config_manager.ConfigManager.get_host", return_value=saved), patch(
            "config_manager.ConfigManager.update_host_last_path"
        ), patch("host_selector.run_browser", return_value="/srv/New Project") as browser:
            self.assertEqual(ssh_dir_browser.main(["devbox", "-p", "2222", "-i", "new key"]), 0)
        browser.assert_called_once_with(
            hostname="example.test", username="dev", port=2222, key_file="new key",
            start_path="/srv", use_password=False, vscode_host="dev-editor",
        )


class ConfigurationTests(unittest.TestCase):
    def test_quick_add_persists_the_vscode_alias(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "hosts.json"
            with patch.object(ConfigManager, "DEFAULT_CONFIG_PATH", str(path)), patch(
                "save_config.sys.argv", ["ssh-browse-config", "quick", "devbox", "dev@example.test",
                                         "-p", "2222", "-i", "dev key", "--vscode-host", "dev-editor"]
            ), redirect_stdout(io.StringIO()):
                self.assertEqual(save_config.main(), 0)
            host = ConfigManager(str(path)).get_host("devbox")
            self.assertEqual((host["port"], host["key_file"], host["vscode_host"]), (2222, "dev key", "dev-editor"))

    def test_failed_host_replacement_keeps_the_previous_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "hosts.json"
            config = ConfigManager(str(path))
            self.assertTrue(config.add_host("devbox", "old.example.test", "dev"))
            with patch("config_manager.os.replace", side_effect=PermissionError("file unavailable")), redirect_stdout(io.StringIO()):
                self.assertFalse(config.add_host("devbox", "new.example.test", "dev", replace=True))
            self.assertEqual(config.get_host("devbox")["hostname"], "old.example.test")
            self.assertEqual(ConfigManager(str(path)).get_host("devbox")["hostname"], "old.example.test")
            self.assertEqual(list(Path(temp).iterdir()), [path])


class LocalServer(paramiko.ServerInterface):
    def __init__(self, user_key):
        self.user_key = user_key

    def check_auth_publickey(self, username, key):
        if username == "dev" and key == self.user_key:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        return "publickey"

    def check_channel_request(self, kind, channel_id):
        if kind == "session":
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED


class LocalSFTP(paramiko.SFTPServerInterface):
    def __init__(self, server, *, root):
        super().__init__(server)
        self.root = root

    def canonicalize(self, path):
        return posixpath.normpath("/" + path.lstrip("/"))

    def _local(self, path):
        return self.root.joinpath(*PurePosixPath(self.canonicalize(path)).parts[1:])

    def list_folder(self, path):
        try:
            return [
                paramiko.SFTPAttributes.from_stat(item.stat(), filename=item.name)
                for item in self._local(path).iterdir()
            ]
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def mkdir(self, path, attr):
        try:
            self._local(path).mkdir()
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)
        return paramiko.SFTP_OK


@contextmanager
def local_ssh_server(host_key, user_key, root):
    client_socket, server_socket = socket.socketpair()
    with client_socket, server_socket:
        transport = paramiko.Transport(server_socket)
        transport.add_server_key(host_key)
        transport.set_subsystem_handler("sftp", paramiko.SFTPServer, LocalSFTP, root=root)
        transport.start_server(event=threading.Event(), server=LocalServer(user_key))
        original_connect = paramiko.SSHClient.connect

        def connect(client, *args, **kwargs):
            return original_connect(client, *args, sock=client_socket, **kwargs)

        try:
            with patch.object(paramiko.SSHClient, "connect", connect):
                yield 2222
        finally:
            transport.close()


class SSHTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host_key = paramiko.RSAKey.generate(2048)
        cls.user_key = paramiko.RSAKey.generate(2048)

    def test_agent_and_default_keys_are_tried_first(self):
        handler = SSHHandler("example.test", "dev")
        with patch.object(handler, "_connect") as connect, patch.object(handler, "_prompt_secret") as prompt:
            self.assertTrue(handler.connect())
        connect.assert_called_once_with(allow_agent=True, look_for_keys=True)
        prompt.assert_not_called()

    def test_known_host_with_encrypted_key_and_real_sftp(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home / ".ssh").mkdir()
            root = home / "remote"
            root.mkdir()
            (root / "My Project").mkdir()
            key_file = home / "dev key"
            self.user_key.write_private_key_file(str(key_file), password="test-passphrase")
            with local_ssh_server(self.host_key, self.user_key, root) as port:
                (home / ".ssh" / "known_hosts").write_text(
                    f"[127.0.0.1]:{port} {self.host_key.get_name()} {self.host_key.get_base64()}\n",
                    encoding="ascii",
                )
                handler = SSHHandler("127.0.0.1", "dev", port, str(key_file), key_passphrase="test-passphrase")
                with patch("ssh_handler.Path.home", return_value=home):
                    self.assertTrue(handler.connect())
                try:
                    browser = DirectoryBrowser(handler, "/")
                    self.assertEqual(handler.open_sftp().normalize("."), "/")
                    self.assertTrue(browser.load_directory("/"))
                    self.assertIn(("My Project", "dir"), browser.items)
                    browser.navigate_to("My Project")
                    self.assertEqual(browser.items, [("..", "dir")])
                    self.assertEqual(browser.make_folder("User's draft"), "Created folder: User's draft")
                    self.assertTrue((root / "My Project" / "User's draft").is_dir())
                finally:
                    handler.disconnect()

    def test_unknown_and_changed_hosts_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home / ".ssh").mkdir()
            for changed in (False, True):
                with self.subTest(changed=changed), local_ssh_server(self.host_key, self.user_key, home) as port:
                    if changed:
                        (home / ".ssh" / "known_hosts").write_text(
                            f"[127.0.0.1]:{port} {self.user_key.get_name()} {self.user_key.get_base64()}\n",
                            encoding="ascii",
                        )
                    handler = SSHHandler("127.0.0.1", "dev", port)
                    with patch("ssh_handler.Path.home", return_value=home), patch.object(
                        handler, "_prompt_secret"
                    ) as prompt, redirect_stderr(io.StringIO()) as stderr:
                        self.assertFalse(handler.connect())
                    prompt.assert_not_called()
                    self.assertIsNone(handler.client)
                    self.assertIn("has changed" if changed else "missing from ~/.ssh/known_hosts", stderr.getvalue())

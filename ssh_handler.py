#!/usr/bin/env python3
"""Manage verified SSH connections and SFTP sessions."""

import getpass
import os
import sys
import warnings
from pathlib import Path
from typing import Optional

import paramiko


class UnknownHostKey(paramiko.SSHException):
    """The server has no entry in the user's known_hosts file."""


class RequireKnownHost(paramiko.RejectPolicy):
    def missing_host_key(self, client, hostname, key):
        raise UnknownHostKey(f"Server {hostname!r} is missing from ~/.ssh/known_hosts")


class SSHHandler:
    """Handle SSH connections and remote operations."""

    def __init__(self, hostname: str, username: str, port: int = 22,
                 key_filename: Optional[str] = None, use_password: bool = False,
                 key_passphrase: Optional[str] = None):
        self.hostname = hostname
        self.username = username
        self.port = port
        self.key_filename = key_filename
        self.use_password = use_password
        self.key_passphrase = key_passphrase
        self.client: Optional[paramiko.SSHClient] = None
        self.connected = False
        self._sftp: Optional[paramiko.SFTPClient] = None

    @staticmethod
    def _load_private_key(key_path, passphrase=None):
        encrypted = False
        for key_class in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
            try:
                return key_class.from_private_key_file(str(key_path), password=passphrase)
            except paramiko.PasswordRequiredException:
                encrypted = True
            except (paramiko.SSHException, ValueError):
                continue

        if encrypted and passphrase is None:
            raise paramiko.PasswordRequiredException(f"Key is encrypted: {key_path}")
        raise paramiko.SSHException(f"Unable to read private key: {key_path}")

    @staticmethod
    def _prompt_secret(prompt):
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(prompt)

    def _unlock_key(self, key_path):
        if self.key_passphrase is not None:
            return self._load_private_key(key_path, self.key_passphrase)

        if not sys.stdin.isatty():
            raise paramiko.PasswordRequiredException(f"Unlock {key_path} in a terminal or add it to your SSH agent.")
        for attempt in range(1, 4):
            passphrase = self._prompt_secret(f"Passphrase for {key_path} ({attempt}/3): ")
            try:
                return self._load_private_key(key_path, passphrase)
            except paramiko.SSHException:
                print("Could not unlock the key.")
        raise paramiko.AuthenticationException(f"Unable to unlock {key_path}")

    def _connect(self, **auth):
        self.disconnect()
        self.client = paramiko.SSHClient()
        known_hosts = Path.home() / ".ssh" / "known_hosts"
        try:
            self.client.load_system_host_keys(str(known_hosts))
        except FileNotFoundError:
            pass
        self.client.set_missing_host_key_policy(RequireKnownHost())
        self.client.connect(
            self.hostname, port=self.port, username=self.username,
            timeout=10, banner_timeout=10, auth_timeout=15, **auth,
        )
        self.connected = True

    def _connect_with_default_keys(self):
        try:
            self._connect(allow_agent=True, look_for_keys=True)
            return
        except (paramiko.AuthenticationException, paramiko.PasswordRequiredException):
            pass
        except paramiko.SSHException as error:
            # Paramiko's default auth path uses this generic error when it found no keys.
            if str(error) != "No authentication methods available":
                raise

        for name in ("id_ed25519", "id_ecdsa", "id_rsa"):
            key_path = Path.home() / ".ssh" / name
            try:
                self._load_private_key(key_path)
            except paramiko.PasswordRequiredException:
                try:
                    self._connect(pkey=self._unlock_key(key_path), allow_agent=False, look_for_keys=False)
                    return
                except paramiko.AuthenticationException:
                    continue
            except (OSError, paramiko.SSHException):
                continue
        if not sys.stdin.isatty():
            raise paramiko.AuthenticationException("No SSH key was accepted. Use an SSH agent, -i, or --password in a terminal.")
        self._connect_with_password()

    def _connect_with_password(self):
        password = self._prompt_secret(f"Password for {self.username}@{self.hostname}: ")
        self._connect(password=password, allow_agent=False, look_for_keys=False)

    def connect(self) -> bool:
        """Check the server's SSH key and authenticate."""
        try:
            if self.use_password:
                self._connect_with_password()
            elif self.key_filename:
                key_path = os.path.expanduser(self.key_filename)
                try:
                    key = self._load_private_key(key_path)
                except paramiko.PasswordRequiredException:
                    key = self._unlock_key(key_path)
                self._connect(pkey=key, allow_agent=False, look_for_keys=False)
            else:
                self._connect_with_default_keys()
            return True
        except UnknownHostKey as error:
            port_option = f" -p {self.port}" if self.port != 22 else ""
            print(error, file=sys.stderr)
            print(f"Verify the server fingerprint with your administrator, then connect once with "
                  f"ssh{port_option} {self.username}@{self.hostname} to save it.", file=sys.stderr)
        except paramiko.BadHostKeyException:
            print(f"The SSH host key for {self.hostname} has changed. "
                  "Verify the new fingerprint before updating known_hosts.", file=sys.stderr)
        except (paramiko.SSHException, OSError, EOFError, getpass.GetPassWarning) as error:
            print(f"SSH connection failed: {error}", file=sys.stderr)
        finally:
            if not self.connected:
                self.disconnect()
        return False

    def open_sftp(self) -> paramiko.SFTPClient:
        """Open or reuse the SFTP session tied to this connection."""
        if not self.connected or self.client is None:
            raise RuntimeError("Not connected to SSH server")
        if self._sftp is None:
            self._sftp = self.client.open_sftp()
            self._sftp.get_channel().settimeout(10)
        return self._sftp

    def execute_command(self, command: str, timeout: int = 10) -> str:
        """Execute a command on the remote server and return its output."""
        if not self.connected or self.client is None:
            raise RuntimeError("Not connected to SSH server")

        try:
            _, stdout, stderr = self.client.exec_command(command, timeout=timeout)
            exit_code = stdout.channel.recv_exit_status()
            output = stdout.read().decode("utf-8", errors="ignore")
            error = stderr.read().decode("utf-8", errors="ignore")
            if exit_code != 0 and error:
                raise RuntimeError(f"Command failed: {error}")
            return output
        except Exception as error:
            raise RuntimeError(f"Command execution failed: {error}") from error

    def disconnect(self):
        """Close the SFTP and SSH sessions."""
        sftp, self._sftp = self._sftp, None
        client, self.client = self.client, None
        self.connected = False
        try:
            if sftp is not None:
                sftp.close()
        finally:
            if client is not None:
                client.close()

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()

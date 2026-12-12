#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends openssh-server ca-certificates curl bash libstdc++6
useradd --create-home --shell /bin/bash smoke
passwd -d smoke
install -d -m 700 -o smoke -g smoke /home/smoke/.ssh
install -m 600 -o smoke -g smoke "$(dirname "$0")/id_rsa.pub" /home/smoke/.ssh/authorized_keys
install -d -o smoke -g smoke "/home/smoke/My Project"
printf '{"folders":[{"path":"."}]}\n' > "/home/smoke/My Project/Release Smoke.code-workspace"
install -d /run/sshd
cat > /tmp/release-smoke-sshd.conf <<'CONFIG'
ListenAddress 127.0.0.1
Port 22222
HostKey /etc/ssh/ssh_host_ed25519_key
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers smoke
AllowTcpForwarding yes
Subsystem sftp internal-sftp
CONFIG
/usr/sbin/sshd -f /tmp/release-smoke-sshd.conf

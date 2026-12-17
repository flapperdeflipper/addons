#!/usr/bin/env python3
"""Smoke test for the soju add-on image (needs Docker; not run by CI).

Builds the image and runs it next to a throwaway IRC server (ngircd). Checks
that a message sent while the user is offline arrives when they reconnect, that
users, networks and the certificate survive a restart, that options never change
an existing user, and that a client IP gets through the nginx setup in DOCS.md.

    python3 -I soju/test/smoke.py [--platform linux/amd64]
"""
import argparse
import json
import re
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

ADDON_DIR = Path(__file__).resolve().parent.parent
IMAGE = "soju-smoke:test"
ALPINE = "alpine:3.25.0"
NET, VOLUME, SOJU, IRCD, NGINX = "soju-smoke", "soju-smoke", "soju-smoke", "soju-smoke-ircd", "soju-smoke-nginx"
SOJU_PORT, IRCD_PORT, NGINX_PORT = 16697, 16667, 16698
PASSWORD = "correct horse: battery staple"

IRCD_CONF = """[Global]
Name = irc.example.org
Info = smoke test
[Options]
Ident = no
PAM = no
DNS = no
"""

# The stream block from DOCS.md, with test addresses and a self-signed cert.
NGINX_CONF = """load_module modules/ngx_stream_module.so;
events {}
stream {
    server {
        listen 6697 ssl;
        ssl_certificate     /tmp/cert.pem;
        ssl_certificate_key /tmp/key.pem;
        proxy_pass     127.0.0.1:16697;
        proxy_protocol on;
        proxy_timeout  2h;
    }
    server {
        listen 127.0.0.1:16697;
        proxy_pass       soju:6697;
        proxy_ssl        on;
        proxy_ssl_verify off;
        proxy_timeout    2h;
    }
}
"""


def sh(*args, check=True, **kwargs):
    return subprocess.run(args, check=check, capture_output=True, text=True, **kwargs)


def logs(name):
    result = sh("docker", "logs", name, check=False)
    return result.stdout + result.stderr


def wait_for(what, probe, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if probe():
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise AssertionError(f"timed out waiting for {what}")


class Client:
    """Just enough IRC to log in, talk and wait for a line."""

    def __init__(self, port, nick, login=None, password=None, tls=True):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=20)
        if tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            self.sock = ctx.wrap_socket(self.sock)
            self.cert = self.sock.getpeercert(binary_form=True)
        self.file = self.sock.makefile("rb")
        if password:
            self.send(f"PASS :{password}")
        self.send(f"NICK {nick}")
        self.send(f"USER {login or nick} 0 * :{nick}")

    def send(self, line):
        self.sock.sendall(line.encode() + b"\r\n")

    def expect(self, *needles):
        seen = []
        try:
            while raw := self.file.readline():
                line = raw.decode(errors="replace").strip()
                seen.append(line)
                if line.startswith("PING"):
                    self.send("PONG" + line[4:])
                if any(needle in line for needle in needles):
                    return line
        except OSError as err:
            seen.append(repr(err))
        raise AssertionError(f"none of {needles} in:\n" + "\n".join(seen))

    def service(self, command, answer):
        self.send(f"PRIVMSG BouncerServ :{command}")
        return self.expect(answer)

    def close(self):
        # Wait until the server has handled everything sent so far: soju drops
        # what is still queued when the connection closes.
        self.send("PING smoke-close")
        self.expect("smoke-close")
        self.send("QUIT")
        self.file.close()
        self.sock.close()


def bob(login="bob/test@smoke", password=PASSWORD, port=SOJU_PORT):
    client = Client(port, "bob", login, password)
    client.expect(" 001 ")
    return client


def start_soju(platform, **options):
    sh("docker", "rm", "-f", SOJU, check=False)
    sh("docker", "run", "--rm", "-i", "-v", f"{VOLUME}:/data", ALPINE,
       "sh", "-c", "umask 077 && cat > /data/options.json", input=json.dumps({
           "hostnames": ["irc.example.org", "192.0.2.10"],
           "accept_proxy_ip": [],
           **options,
       }))
    sh("docker", "run", "-d", "--init", "--name", SOJU, *platform,
       "--network", NET, "--network-alias", "soju",
       "-p", f"127.0.0.1:{SOJU_PORT}:6697", "-v", f"{VOLUME}:/data", "-v", f"{VOLUME}:/ssl:ro", IMAGE)


def wait_listening():
    wait_for("soju", lambda: 'listening on "ircs://"' in logs(SOJU))


def expect_refusal(platform, message, **options):
    start_soju(platform, **options)
    code = sh("docker", "wait", SOJU, timeout=60).stdout.strip()
    output = logs(SOJU)
    assert code == "1" and message in output, f"exit {code}:\n{output}"


def run(platform):
    sh("docker", "network", "create", NET)
    sh("docker", "run", "-d", "--name", IRCD, "--network", NET, "--network-alias", "ircd",
       "-p", f"127.0.0.1:{IRCD_PORT}:6667", "-e", f"CONF={IRCD_CONF}", ALPINE, "sh", "-c",
       'apk add --no-cache ngircd && printf "%s" "$CONF" > /tmp/ngircd.conf'
       " && exec ngircd -n -f /tmp/ngircd.conf")
    wait_for("ngircd", lambda: "Now listening" in logs(IRCD) or "ready" in logs(IRCD).lower())

    user = {"username": "bob", "password": PASSWORD, "admin": True}
    expect_refusal(platform, "set a username",
                   users=[{"username": "", "password": "", "admin": True}])
    expect_refusal(platform, "needs a password", users=[{**user, "password": ""}])
    expect_refusal(platform, "unresolved !secret", users=[{**user, "password": "!secret irc"}])
    expect_refusal(platform, "longer than 72 bytes", users=[{**user, "password": "x" * 73}])
    expect_refusal(platform, "prefix length above 0", users=[user], accept_proxy_ip=["0.0.0.0/0"])
    print("ok: bad options are refused with a reason")

    start_soju(platform, users=[user, {"username": "alice", "password": PASSWORD, "admin": False}])
    wait_listening()
    client = bob("bob")
    cert = client.cert
    client.service("network create -addr irc+insecure://ircd:6667 -name test", "created network")
    client.service("user status", "alice")
    client.close()
    print("ok: admin logs in over TLS and adds a network")

    client = Client(SOJU_PORT, "alice", "alice", PASSWORD)
    client.service("help", "available commands")
    client.send("PRIVMSG BouncerServ :user create -username mallory -password x")
    client.expect("admin", "permission", "unknown")
    client.close()
    client = Client(SOJU_PORT, "bob", "bob", "wrong")
    client.expect(" 464 ", "ERROR", "FAIL")
    print("ok: a wrong password is refused, a normal user can't create users")

    client = bob()
    client.send("JOIN #smoke")
    client.expect(" 366 ")
    carol = Client(IRCD_PORT, "carol", tls=False)
    carol.expect(" 376 ", " 422 ")
    carol.send("JOIN #smoke")
    carol.expect(" 366 ")
    # soju replays from the last message a client has acknowledged (the PING it
    # sends after each one), so bob has to see one before leaving.
    carol.send("PRIVMSG #smoke :sent while bob was here")
    client.expect("sent while bob was here")
    client.expect("PING")
    client.close()
    time.sleep(1)
    carol.send("NAMES #smoke")
    names = carol.expect(" 353 ")
    assert "bob" in names, f"soju left the channel with its client: {names}"
    carol.send("PRIVMSG #smoke :sent while bob was away")
    time.sleep(2)
    client = bob()
    client.expect("sent while bob was away")
    client.close()
    print("ok: soju stays in the channel and replays what was missed")

    top = sh("docker", "exec", SOJU, "ps", "-o", "user,args").stdout
    assert any(line.split()[0] == "soju" and "/etc/soju/config" in line
               for line in top.splitlines()[1:]), top
    modes = sh("docker", "exec", SOJU, "stat", "-c", "%a %U", "/data/soju", "/run/soju/key.pem").stdout
    assert modes.split() == ["700", "soju", "400", "soju"], modes
    assert PASSWORD not in logs(SOJU), "password in the log"
    assert "bob" in sh("docker", "exec", SOJU, "sojuctl", "user", "status").stdout
    print("ok: runs as soju, private files, no password in the log, sojuctl works")

    # New container, same /data: a different password, alice gone from the list.
    start_soju(platform, message_expiry_days=30,
               users=[{**user, "password": "changed in the options"}])
    wait_listening()
    client = bob()
    assert client.cert == cert, "certificate changed across restart"
    client.send("NAMES #smoke")
    client.expect(" 366 ")
    client.close()
    Client(SOJU_PORT, "alice", "alice", PASSWORD).expect(" 001 ")
    print("ok: users, networks, channels and certificate survive, options don't change users")

    sh("docker", "kill", "-s", "KILL", SOJU)
    before = logs(SOJU).count('listening on "ircs://"')
    sh("docker", "start", SOJU)
    wait_for("soju after a kill", lambda: logs(SOJU).count('listening on "ircs://"') > before)
    bob().close()
    time.sleep(1)

    before = len(logs(SOJU))
    for _ in range(3):
        socket.create_connection(("127.0.0.1", SOJU_PORT), timeout=5).close()
    time.sleep(2)
    # soju may still be rejoining its networks, which it logs as upstream.
    new = [line for line in logs(SOJU)[before:].splitlines() if 'upstream "' not in line]
    assert not new, "the watchdog's bare TCP probes fill the log:\n" + "\n".join(new)
    print("ok: starts again after being killed, watchdog probes leave no log lines")

    sh("docker", "run", "-d", "--name", NGINX, "--network", NET,
       "-p", f"127.0.0.1:{NGINX_PORT}:6697", "-e", f"CONF={NGINX_CONF}", ALPINE, "sh", "-c",
       "apk add --no-cache nginx nginx-mod-stream openssl"
       " && openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes"
       " -keyout /tmp/key.pem -out /tmp/cert.pem -days 1 -subj /CN=irc.example.org"
       ' && printf "%s" "$CONF" > /tmp/nginx.conf && exec nginx -g "daemon off;" -c /tmp/nginx.conf')
    proxy_ip = sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                  NGINX).stdout.strip()
    # /data is mounted on /ssl as well: the self-signed pair doubles as a
    # certificate from /ssl.
    start_soju(platform, users=[], accept_proxy_ip=[proxy_ip],
               certfile="ssl/cert.pem", keyfile="ssl/key.pem")
    wait_listening()
    assert "TLS: /ssl/ssl/cert.pem" in logs(SOJU)
    wait_for("nginx", lambda: sh("docker", "exec", NGINX, "nc", "-z", "127.0.0.1", "16697",
                                 check=False).returncode == 0)
    bob().close()
    print("ok: certificate from /ssl, no users needed in the options once they exist")

    before = len(logs(SOJU))
    client = bob(port=NGINX_PORT)
    client.close()
    time.sleep(1)
    seen = re.findall(r'downstream "([0-9.]+):', logs(SOJU)[before:])
    assert seen and proxy_ip not in seen, f"soju saw {seen}, the proxy is {proxy_ip}"
    print("ok: the client address gets through nginx")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", default="")
    args = parser.parse_args()
    platform = ["--platform", args.platform] if args.platform else []

    print("building", IMAGE)
    sh("docker", "build", *platform, "-t", IMAGE, str(ADDON_DIR))

    # A volume, not a bind mount: file owners are not real on a Mac bind mount.
    sh("docker", "volume", "create", VOLUME)
    try:
        run(platform)
    except BaseException:
        print(logs(SOJU), file=sys.stderr)
        raise
    finally:
        sh("docker", "rm", "-f", SOJU, IRCD, NGINX, check=False)
        sh("docker", "network", "rm", NET, check=False)
        sh("docker", "volume", "rm", VOLUME, check=False)
    print("smoke test passed")


if __name__ == "__main__":
    main()

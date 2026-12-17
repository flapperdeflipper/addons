# soju

An IRC bouncer. soju stays connected to your IRC networks, stores the messages,
and gives every client the history it missed. One login serves several networks
and several clients at once.

## Setup

1. Set a username and password under `users` and start the add-on.
2. Connect an IRC client:
   - Server: `<home-assistant-host>`, port `6697`, TLS on
   - Username and password: the ones you set (SASL PLAIN or server password)
   - With the default self-signed certificate, trust it once.
3. Add a network by sending a message to `BouncerServ`:

   ```
   /msg BouncerServ network create -addr irc.libera.chat -name libera
   ```

4. Join channels as usual. soju remembers them and rejoins by itself.

Clients that support `soju.im/bouncer-networks` show all networks over one
connection. For any other client, add one connection per network and put the
network and a name for the client in the username:

```
alice/libera@laptop
```

The `@laptop` part keeps track of what that client has seen. Clients without
the IRCv3 `chathistory` extension only get missed messages after they have
received at least one message on that network under that name.

## Managing networks

Everything goes through `BouncerServ`, for example:

```
/msg BouncerServ help
/msg BouncerServ network status
/msg BouncerServ network update libera -nick alice
/msg BouncerServ sasl set-plain -network libera <account> <password>
/msg BouncerServ user update -password <new password>
```

SASL settings apply from the next connection to the network.
`network update libera` reconnects.

Commands that contain a password may end up in your client's own log.

See the [soju manual](https://soju.im/doc/soju.1.html) for all commands.

## Options

```yaml
users:
  - username: alice
    password: "!secret irc_password"
    admin: true
hostnames:
  - homeassistant.local
accept_proxy_ip: []
# certfile: fullchain.pem
# keyfile: privkey.pem
# message_expiry_days: 365
```

- **users**: logins to create on start. The options only create users: they
  never change the password or admin flag of an existing user, and removing an
  entry does not delete the user. Use `BouncerServ` for that. Once a user
  exists, its password can be emptied here. Admins can manage users.
- **hostnames**: names and IP addresses for the self-signed certificate. The
  first one is also the server name soju presents to clients.
- **certfile / keyfile**: use a certificate from `/ssl` instead. Restart the
  add-on after the files are renewed.
- **accept_proxy_ip**: proxies to trust, see [below](#behind-nginx).
- **message_expiry_days**: delete older messages. By default everything is
  kept, so the database and the backups keep growing.

## Forgotten password

From a shell on the host, as root:

```console
docker exec -it <container> su-exec soju sojudb change-password alice
```

Restart the add-on afterwards.

## Storage and backups

Users, networks and messages are in `/data/soju/main.db` (SQLite), which is part
of the add-on's Home Assistant backup. The add-on stops during a backup, so it
drops off IRC for that time. User passwords are hashed, but the credentials for
your IRC networks are in there readable: soju needs them to log in.

## Behind nginx

A TLS proxy with a real certificate works with one plain `stream` server, but
then every connection seems to come from the proxy. To pass the client address
on, list the proxy in `accept_proxy_ip` and use two hops:

```nginx
stream {
    server {
        listen 6697 ssl;
        ssl_certificate     /etc/letsencrypt/live/irc.example.org/fullchain.pem;
        ssl_certificate_key /etc/letsencrypt/live/irc.example.org/privkey.pem;
        proxy_pass     127.0.0.1:16697;
        proxy_protocol on;
        proxy_timeout  2h;
    }
    server {
        listen 127.0.0.1:16697;
        proxy_pass       <home-assistant-ip>:6697;
        proxy_ssl        on;
        proxy_ssl_verify off;   # the add-on's certificate is self-signed
        proxy_timeout    2h;
    }
}
```

The second hop is needed because soju expects the PROXY header inside the TLS
session, while nginx sends its own before TLS starts. `proxy_protocol on`
together with `proxy_ssl on` in one server does not work.

## Limits

- IRC over TLS only: no plaintext port, web client, file uploads or ident.
- soju comes from Alpine's packages and is updated when the image is rebuilt.
- amd64 only.

## Development

`test/smoke.py` builds the image and tests it against a real IRC server (needs
Docker; CI does not run it):

```console
python3 -I soju/test/smoke.py --platform linux/amd64
```

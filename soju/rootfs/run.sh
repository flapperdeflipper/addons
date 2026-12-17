#!/usr/bin/env bash
set -Eeuo pipefail
# Keep 'set -e' active inside $(...).
shopt -s inherit_errexit

# soju IRC bouncer. Runs as root to prepare, from /data/options.json:
#   * /etc/soju/config          the soju config, rewritten on every start
#   * /run/soju/{cert,key}.pem  /ssl/<certfile> or a self-signed certificate
#   * /data/soju/main.db        users from the options that don't exist yet
# then execs soju as the unprivileged soju user. Networks, channels and
# everything else are managed over IRC, through BouncerServ.

OPTIONS_JSON="/data/options.json"
SSL_DIR="/ssl"
DATA_DIR="/data/soju"
SELF_SIGNED_DIR="/data/ssl"
RUN_DIR="/run/soju"
CONFIG="/etc/soju/config"
DB="${DATA_DIR}/main.db"

# Self-signed certificates: macOS refuses TLS server certificates valid for more
# than 825 days, even when trusted by hand. Renewed when < 30 days are left.
SELF_SIGNED_DAYS=825
RENEW_SECONDS=$((30 * 24 * 3600))

# No '/' and '@': clients log in as <username>/<network>@<client>.
USERNAME_RE='^[A-Za-z0-9_][A-Za-z0-9._-]*$'
HOSTNAME_RE='^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$'
IPV4_RE='^[0-9]{1,3}(\.[0-9]{1,3}){3}$'
IPV6_RE='^[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*$'

log() { echo "[soju] $*"; }
die() {
    echo "[soju] ERROR: $*" >&2
    exit 1
}
as_soju() { su-exec soju:soju "$@"; }

# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------
[[ -f "${OPTIONS_JSON}" ]] || die "missing options file at ${OPTIONS_JSON}"

# Supervisor expands '!secret <key>' when it writes options.json. A value that is
# still a '!secret ...' string means the key is missing from secrets.yaml.
if grep -q '"!secret ' "${OPTIONS_JSON}"; then
    refs="$(grep -o '"!secret [^"]*"' "${OPTIONS_JSON}" | sort -u | tr '\n' ' ' || true)"
    die "unresolved !secret reference in options: ${refs}"
fi

option() { jq -r "$1" "${OPTIONS_JSON}"; }

CERTFILE="$(option '.certfile // ""')"
KEYFILE="$(option '.keyfile // ""')"
EXPIRY_DAYS="$(option '.message_expiry_days // ""')"
USER_COUNT="$(option '.users // [] | length')"

HOSTNAMES=()
hostnames="$(option '.hostnames // [] | .[]')"
[[ -z "${hostnames}" ]] || mapfile -t HOSTNAMES <<<"${hostnames}"
((${#HOSTNAMES[@]} > 0)) || die "hostnames must list at least one name"

san=""
for name in "${HOSTNAMES[@]}"; do
    if [[ "${name}" =~ ${IPV4_RE} || "${name}" =~ ${IPV6_RE} ]]; then
        san+="${san:+,}IP:${name}"
    elif [[ "${name}" =~ ${HOSTNAME_RE} ]]; then
        san+="${san:+,}DNS:${name}"
    else
        die "hostnames: '${name}' is not a hostname or IP address"
    fi
done

PROXIES=()
proxies="$(option '.accept_proxy_ip // [] | .[]')"
if [[ -n "${proxies}" ]]; then
    while IFS= read -r proxy; do
        address="${proxy%%/*}"
        if [[ "${address}" =~ ${IPV4_RE} ]]; then
            bits=32
        elif [[ "${address}" =~ ${IPV6_RE} ]]; then
            bits=128
        else
            die "accept_proxy_ip: '${proxy}' is not an IP address or CIDR"
        fi
        # soju only takes CIDRs.
        [[ "${proxy}" == */* ]] || proxy="${proxy}/${bits}"
        [[ "${proxy##*/}" =~ ^[1-9][0-9]*$ ]] \
            || die "accept_proxy_ip: '${proxy}' needs a prefix length above 0; list the proxy addresses, not every source"
        PROXIES+=("${proxy}")
    done <<<"${proxies}"
fi

# ---------------------------------------------------------------------------
# TLS
# ---------------------------------------------------------------------------
self_signed() {
    local names stored=""
    names="$(printf '%s\n' "${HOSTNAMES[@]}")"
    install -d -m 0700 "${SELF_SIGNED_DIR}"
    [[ ! -f "${SELF_SIGNED_DIR}/hostnames" ]] || stored="$(<"${SELF_SIGNED_DIR}/hostnames")"
    if [[ -f "${cert}" && -f "${key}" && "${stored}" == "${names}" ]] \
        && openssl x509 -in "${cert}" -noout -checkend "${RENEW_SECONDS}" >/dev/null; then
        log "TLS: self-signed certificate for ${HOSTNAMES[*]}"
        return
    fi
    log "TLS: generating a self-signed certificate for ${HOSTNAMES[*]} (valid ${SELF_SIGNED_DAYS} days)"
    (
        umask 077
        openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
            -keyout "${key}.new" -out "${cert}.new" \
            -days "${SELF_SIGNED_DAYS}" -subj "/CN=${HOSTNAMES[0]}" \
            -addext "subjectAltName=${san}" \
            -addext "basicConstraints=critical,CA:FALSE" \
            -addext "keyUsage=critical,digitalSignature" \
            -addext "extendedKeyUsage=serverAuth" 2>/dev/null
    ) || die "TLS: generating the self-signed certificate failed"
    mv -f "${key}.new" "${key}"
    mv -f "${cert}.new" "${cert}"
    printf '%s\n' "${names}" >"${SELF_SIGNED_DIR}/hostnames"
}

if [[ -n "${CERTFILE}" || -n "${KEYFILE}" ]]; then
    [[ -n "${CERTFILE}" && -n "${KEYFILE}" ]] \
        || die "set both certfile and keyfile, or neither for a self-signed certificate"
    cert="${SSL_DIR}/${CERTFILE}"
    key="${SSL_DIR}/${KEYFILE}"
    [[ -f "${cert}" ]] || die "certfile ${cert} not found"
    [[ -f "${key}" ]] || die "keyfile ${key} not found"
    log "TLS: ${cert}"
else
    cert="${SELF_SIGNED_DIR}/cert.pem"
    key="${SELF_SIGNED_DIR}/key.pem"
    self_signed
fi

# soju can't read root's key, so it gets its own copy outside /data.
install -d -m 0700 -o soju -g soju "${RUN_DIR}" "${DATA_DIR}"
install -m 0400 -o soju -g soju "${cert}" "${RUN_DIR}/cert.pem"
install -m 0400 -o soju -g soju "${key}" "${RUN_DIR}/key.pem"

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
{
    echo "listen ircs://"
    # For sojuctl inside the container.
    echo "listen unix+admin://${RUN_DIR}/admin"
    echo "hostname ${HOSTNAMES[0]}"
    echo "tls ${RUN_DIR}/cert.pem ${RUN_DIR}/key.pem"
    echo "db sqlite3 ${DB}"
    echo "message-store db"
    [[ -z "${EXPIRY_DAYS}" ]] || echo "message-expiry ${EXPIRY_DAYS}d"
    ((${#PROXIES[@]} == 0)) || echo "accept-proxy-ip ${PROXIES[*]}"
} >"${CONFIG}"

# ---------------------------------------------------------------------------
# Users: created once, never changed afterwards
# ---------------------------------------------------------------------------
declare -A EXISTING=()
if [[ -f "${DB}" ]]; then
    # The table is missing when the very first start was interrupted.
    has_table="$(as_soju sqlite3 "${DB}" "SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name = 'User'")"
    if [[ "${has_table}" == 1 ]]; then
        existing="$(as_soju sqlite3 "${DB}" 'SELECT username FROM User')"
        while IFS= read -r username; do
            [[ -z "${username}" ]] || EXISTING["${username}"]=1
        done <<<"${existing}"
    fi
fi

for ((i = 0; i < USER_COUNT; i++)); do
    username="$(option ".users[${i}].username // \"\"")"
    [[ -n "${username}" ]] || die "users[${i}]: set a username in the add-on configuration"
    [[ "${username}" =~ ${USERNAME_RE} ]] \
        || die "users[${i}]: username '${username}' is invalid (A-Z a-z 0-9 . _ -, not starting with . or -)"
    [[ -z "${EXISTING[${username}]:-}" ]] || continue

    password="$(option ".users[${i}].password // \"\"")"
    [[ -n "${password}" ]] || die "users: '${username}' is new and needs a password"
    [[ "${password}" != *[[:cntrl:]]* ]] || die "users: the password of '${username}' contains control characters"
    # bcrypt, which soju hashes with, takes 72 bytes at most.
    bytes="$(printf '%s' "${password}" | wc -c)"
    ((bytes <= 72)) || die "users: the password of '${username}' is longer than 72 bytes"

    args=(create-user "${username}")
    admin="$(option ".users[${i}].admin // false")"
    [[ "${admin}" != true ]] || args+=(-admin)
    # Password goes in on stdin, never on a command line.
    output="$(printf '%s\n' "${password}" | as_soju sojudb -config "${CONFIG}" "${args[@]}" 2>&1)" \
        || die "creating user '${username}' failed: ${output}"
    EXISTING["${username}"]=1
    log "created user '${username}'"
done
unset password

((${#EXISTING[@]} > 0)) || die "users must list at least one user"
log "${#EXISTING[@]} user(s): ${!EXISTING[*]}"

# A killed container leaves its socket behind, and soju won't start over it.
rm -f "${RUN_DIR}/admin"

log "serving IRC over TLS on port 6697, database ${DB}"
exec su-exec soju:soju soju -config "${CONFIG}"

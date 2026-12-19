# https://developers.home-assistant.io/docs/add-ons/configuration#add-on-dockerfile
ARG BUILD_FROM=alpine:3.25.1
FROM ${BUILD_FROM}

# Plain Alpine with soju, no s6-overlay: run.sh prepares the config, TLS and
# users as root, then execs soju as the soju user (Docker's init reaps).
# The user is created before the package does it, with fixed ids, so files in
# /data keep their owner across image rebuilds.
# sqlite is the command line tool, used to see which users already exist.
# hadolint ignore=DL3018
RUN addgroup -S -g 6697 soju \
    && adduser -S -D -H -u 6697 -G soju -h /var/empty -s /sbin/nologin soju \
    && apk add --no-cache \
        bash \
        jq \
        openssl \
        soju \
        sqlite \
        su-exec

COPY rootfs /
RUN chmod +x /run.sh

# io.hass.* labels are injected by home-assistant/builder.
EXPOSE 6697
ENTRYPOINT ["/run.sh"]

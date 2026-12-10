"""One Ingress application and MQTT publisher for independent AI usage providers."""

import logging
import signal
import sys
import threading
from contextlib import ExitStack

from broker import resolve_broker
from config import data_directory, load_options
from mqtt_publisher import MqttPublisher
from providers import create_providers
from retained import RetainedTopics
from service import UsageService
from storage import private_directory
from supervisor import Supervisor
from web import make_server

LOG = logging.getLogger("ai_usage_proxy")


def configure_logging() -> None:
    # Docker's journald driver files stderr as priority err and stdout as info,
    # so INFO/DEBUG go to stdout and only WARNING and up to stderr.
    stdout = logging.StreamHandler(sys.stdout)
    stdout.addFilter(lambda record: record.levelno < logging.WARNING)
    stderr = logging.StreamHandler(sys.stderr)
    stderr.setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[stdout, stderr],
    )


def main() -> None:
    configure_logging()
    root = private_directory(data_directory())
    options = load_options(root)
    supervisor = Supervisor.from_environment()
    service = UsageService(create_providers(root), options.poll_interval)
    publisher = MqttPublisher(
        options,
        RetainedTopics(root / "mqtt_manifest.json", owners=tuple(service.providers)),
        broker=lambda: resolve_broker(options, supervisor),
        refresh=service.refresh,
    )
    service.subscribe(publisher.publish)
    server = make_server(service, publisher, addon_slug=supervisor.addon_slug())

    shutdown = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: shutdown.set())
    # Closed in reverse: the dashboard first, the publisher's offline
    # status last.
    with ExitStack() as running:
        for component in (publisher, service, server):
            component.start()
            running.callback(component.close)
        LOG.info("AI Usage Proxy listening on Ingress port 8237")
        shutdown.wait()


if __name__ == "__main__":
    main()

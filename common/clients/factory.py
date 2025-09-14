import uuid

from confluent_kafka import Consumer, Producer

from bot_service.clients.scrapper_http_client import ScrapperHttpClient
from bot_service.clients.scrapper_kafka_client import ScrapperKafkaClient
from common.clients.interfaces import BotClientProtocol, ScrapperClientProtocol
from common.settings.app import app_settings
from common.settings.kafka import kafka_settings
from scrapper_service.clients.bot_http_client import BotHttpClient
from scrapper_service.clients.bot_kafka_client import BotKafkaClient


def get_bot_client() -> BotClientProtocol:
    if app_settings.message_transport == "kafka":
        prod = Producer({"bootstrap.servers": kafka_settings.kafka_bootstrap_servers})
        return BotKafkaClient(prod, kafka_settings.kafka_bot_topic)
    return BotHttpClient()


def get_scrapper_client() -> ScrapperClientProtocol:
    if app_settings.message_transport == "http":
        return ScrapperHttpClient()
    if app_settings.message_transport == "kafka":
        producer = Producer({"bootstrap.servers": kafka_settings.kafka_bootstrap_servers})
        consumer_conf = {
            "bootstrap.servers": kafka_settings.kafka_bootstrap_servers,
            "group.id": f"scrapper-client-{uuid.uuid4()}",
            "auto.offset.reset": "latest",
            "enable.auto.commit": False,
        }
        consumer = Consumer(consumer_conf)
        return ScrapperKafkaClient(
            producer,
            consumer,
            kafka_settings.kafka_scrapper_req_topic,
            kafka_settings.kafka_scrapper_rep_topic,
        )
    raise ValueError("Unknown message transport")

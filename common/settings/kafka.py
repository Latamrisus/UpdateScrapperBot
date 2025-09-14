from pydantic import Field

from common.settings.base import BaseAppSettings


class KafkaSettings(BaseAppSettings):
    kafka_bootstrap_servers: str = Field("kafka:9092")
    kafka_bot_topic: str = Field("bot-updates")
    kafka_scrapper_req_topic: str = Field("scrapper-requests")
    kafka_scrapper_rep_topic: str = Field("scrapper-replies")
    kafka_dlq_topic: str = Field("dlq")


kafka_settings = KafkaSettings()

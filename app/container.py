from __future__ import annotations

from dataclasses import dataclass

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import Settings
from app.database import Database
from app.repository import ItemRepository
from app.services.album import AlbumService
from app.services.events import EventBroker
from app.services.feishu import FeishuBotService
from app.services.items import ItemService
from app.services.llm import LLMService
from app.services.scheduler import SchedulerService
from app.services.songloft import SongloftClient
from app.services.templates import TemplateService
from app.services.undo import UndoService
from app.services.voice import VoiceService
from app.services.weather import WeatherService


@dataclass
class AppServices:
    settings: Settings
    database: Database
    repository: ItemRepository
    broker: EventBroker
    undo: UndoService
    items: ItemService
    llm: LLMService
    songloft: SongloftClient
    voice: VoiceService
    scheduler_service: SchedulerService
    feishu: FeishuBotService
    album: AlbumService
    templates: TemplateService
    weather: WeatherService
    apscheduler: AsyncIOScheduler | None = None
    scheduler_running: bool = False


def build_services(
    settings: Settings,
    *,
    apscheduler: AsyncIOScheduler | None = None,
) -> AppServices:
    database = Database(settings.database_path)
    database.init()
    repository = ItemRepository(database)
    broker = EventBroker()
    undo = UndoService()
    album = AlbumService(settings, database, broker)
    templates = TemplateService(database, broker)
    weather = WeatherService(settings, broker)
    items = ItemService(repository, broker, undo, settings)
    llm = LLMService(settings)
    songloft = SongloftClient(settings)
    voice = VoiceService(items, llm, songloft, settings, weather=weather)
    scheduler_service = SchedulerService(
        repository=repository,
        broker=broker,
        database=database,
        songloft=songloft,
        settings=settings,
        weather=weather,
    )
    feishu = FeishuBotService(settings, voice)
    return AppServices(
        settings=settings,
        database=database,
        repository=repository,
        broker=broker,
        undo=undo,
        items=items,
        llm=llm,
        songloft=songloft,
        voice=voice,
        scheduler_service=scheduler_service,
        feishu=feishu,
        album=album,
        templates=templates,
        weather=weather,
        apscheduler=apscheduler,
        scheduler_running=bool(apscheduler and apscheduler.running),
    )


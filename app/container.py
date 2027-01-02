from __future__ import annotations

from dataclasses import dataclass

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import Settings
from app.database import Database
from app.plugins import BUILTIN_PLUGINS, PLUGIN_PRESETS, PluginHost
from app.repository import ItemRepository
from app.services.album import AlbumService
from app.services.email_intake import EmailIntakeService
from app.services.events import EventBroker
from app.services.feishu import FeishuBotService
from app.services.ics_import import IcsImportService
from app.services.items import ItemService
from app.services.kid_chores import KidChoresService
from app.services.llm import LLMService
from app.services.meal_plan import MealPlanService
from app.services.quiet_hours import QuietHoursService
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
    plugins: PluginHost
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
    meal_plan: MealPlanService
    kid_chores: KidChoresService
    ics_import: IcsImportService
    quiet_hours: QuietHoursService
    email_intake: EmailIntakeService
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
    plugins = PluginHost(database, broker, BUILTIN_PLUGINS, PLUGIN_PRESETS)
    undo = UndoService()
    album = AlbumService(settings, database, broker)
    templates = TemplateService(database, broker)
    meal_plan = MealPlanService(database, broker)
    kid_chores = KidChoresService(database, broker)
    ics_import = IcsImportService(settings, database, broker)
    quiet_hours = QuietHoursService(database, broker)
    email_intake = EmailIntakeService(database, broker)
    weather = WeatherService(settings, broker)
    items = ItemService(
        repository,
        broker,
        undo,
        settings,
        plugins=plugins,
        meal_plan=meal_plan,
        kid_chores=kid_chores,
        ics_import=ics_import,
    )
    llm = LLMService(settings)
    songloft = SongloftClient(settings)
    voice = VoiceService(items, llm, songloft, settings, weather=weather, plugins=plugins)
    scheduler_service = SchedulerService(
        repository=repository,
        broker=broker,
        database=database,
        songloft=songloft,
        settings=settings,
        weather=weather,
        plugins=plugins,
        quiet_hours=quiet_hours,
    )
    feishu = FeishuBotService(settings, voice)
    return AppServices(
        settings=settings,
        database=database,
        repository=repository,
        broker=broker,
        plugins=plugins,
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
        meal_plan=meal_plan,
        kid_chores=kid_chores,
        ics_import=ics_import,
        quiet_hours=quiet_hours,
        email_intake=email_intake,
        apscheduler=apscheduler,
        scheduler_running=bool(apscheduler and apscheduler.running),
    )


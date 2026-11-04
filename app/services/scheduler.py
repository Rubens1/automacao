from zoneinfo import ZoneInfo

from app.services.simulation import simulate_daily_campaign


def start_scheduler(app):
    from apscheduler.schedulers.background import BackgroundScheduler

    timezone_name = app.config["SCHEDULE_TIMEZONE"]
    zone = ZoneInfo(timezone_name)
    scheduler = BackgroundScheduler(timezone=zone)

    def run_campaign():
        with app.app_context():
            result = simulate_daily_campaign(
                timezone_name=app.config["SCHEDULE_TIMEZONE"],
            )
            app.logger.info(
                "Data %s: %d simulações registradas.",
                result["cycle_key"],
                result["created"],
            )

    scheduler.add_job(
        run_campaign,
        trigger="cron",
        day_of_week=app.config["SCHEDULE_DAY_OF_WEEK"],
        hour=app.config["SCHEDULE_HOUR"],
        minute=app.config["SCHEDULE_MINUTE"],
        timezone=zone,
        id="weekly-simulation",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    return scheduler

from celery import shared_task


@shared_task
def pulse_tick():
    from .service import tick

    tick()

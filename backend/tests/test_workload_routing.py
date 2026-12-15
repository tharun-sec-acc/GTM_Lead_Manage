from app.tasks import celery_app


def test_routed_tasks_are_registered_and_consumable():
    router = celery_app.amqp.router
    for name, route in celery_app.conf.task_routes.items():
        assert name in celery_app.tasks
        assert router.route({}, name)["queue"].name == route["queue"]
    assert router.route({}, "app.tasks.ping")["queue"].name == "celery"
    assert router.route({}, "app.telephony.recording_pipeline")["queue"].name == "media"
    assert router.route({}, "app.tasks.import_batch")["queue"].name == "imports"
    assert router.route({}, "app.tasks.dispatch_customer_events")["queue"].name == "critical"

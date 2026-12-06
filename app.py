"""Flask application factory and HTTP routes for Find My Course."""

from flask import Flask, jsonify, render_template, request

from adapters import (
    CourseraAdapter,
    EdxSampleAdapter,
    MicrosoftLearnAdapter,
    ProviderAdapter,
    UdemyAdapter,
)
from config import Config
from controller import SearchController
from models import FilterCriteria
from normalizer import DataNormalizer
from repository import CourseRepository


def build_default_adapters(cfg: Config) -> list[ProviderAdapter]:
    """Instantiate default modular provider adapters from configuration."""
    normalizer = DataNormalizer()
    return [
        MicrosoftLearnAdapter(
            base_url=cfg.MSLEARN_BASE_URL,
            timeout=cfg.REQUEST_TIMEOUT_SECONDS,
            normalizer=normalizer,
        ),
        CourseraAdapter(
            api_key=cfg.COURSERA_API_KEY,
            base_url=cfg.COURSERA_BASE_URL,
            timeout=cfg.REQUEST_TIMEOUT_SECONDS,
            enable_sample_fallback=cfg.ENABLE_SAMPLE_FALLBACK,
            normalizer=normalizer,
        ),
        UdemyAdapter(
            client_id=cfg.UDEMY_CLIENT_ID,
            client_secret=cfg.UDEMY_CLIENT_SECRET,
            base_url=cfg.UDEMY_BASE_URL,
            timeout=cfg.REQUEST_TIMEOUT_SECONDS,
            enable_sample_fallback=cfg.ENABLE_SAMPLE_FALLBACK,
            normalizer=normalizer,
        ),
        EdxSampleAdapter(
            enable_sample_fallback=cfg.ENABLE_SAMPLE_FALLBACK,
            normalizer=normalizer,
        ),
    ]


def create_app(
    cfg: Config | None = None,
    adapters: list[ProviderAdapter] | None = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    app_cfg = cfg or Config()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = app_cfg.SECRET_KEY

    repository = CourseRepository(app_cfg.DATABASE_PATH)
    active_adapters = adapters if adapters is not None else build_default_adapters(app_cfg)
    controller = SearchController(
        adapters=active_adapters,
        repository=repository,
        cache_ttl_seconds=app_cfg.CACHE_TTL_SECONDS,
        adapter_timeout_seconds=app_cfg.REQUEST_TIMEOUT_SECONDS + 2.0,
    )

    @app.get("/")
    def index():
        providers = repository.get_providers()
        return render_template("index.html", providers=providers)

    @app.get("/admin")
    def admin_page():
        providers = repository.get_providers()
        recent_logs = repository.get_recent_logs(limit=15)
        return render_template(
            "admin.html", providers=providers, recent_logs=recent_logs
        )

    @app.get("/api/search")
    def api_search():
        raw_providers = request.args.get("providers", "")
        providers_list = [
            p.strip() for p in raw_providers.split(",") if p.strip()
        ]

        max_price_raw = request.args.get("max_price", "").strip()
        max_price: float | None = None
        if max_price_raw:
            try:
                max_price = float(max_price_raw)
            except ValueError:
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "Maximum price must be a valid number.",
                            "courses": [],
                            "total": 0,
                        }
                    ),
                    400,
                )

        criteria = FilterCriteria(
            keyword=request.args.get("q", ""),
            providers=providers_list,
            price_type=request.args.get("price_type", "all").strip().lower() or "all",
            max_price=max_price,
            level=request.args.get("level", "all").strip().lower() or "all",
            duration_bucket=request.args.get("duration", "all").strip().lower() or "all",
            certificate=request.args.get("certificate", "all").strip().lower() or "all",
            sort_by=request.args.get("sort", "relevance").strip().lower() or "relevance",
        )

        result = controller.handle_search(criteria)
        status_code = 200 if result["ok"] else 400
        return jsonify(result), status_code

    @app.get("/api/courses/<path:course_id>")
    def api_course_detail(course_id: str):
        course = repository.get_course_by_id(course_id)
        if not course:
            return jsonify({"ok": False, "error": "Course not found."}), 404
        return jsonify({"ok": True, "course": course.get_details()})

    @app.get("/api/providers")
    def api_providers():
        return jsonify({"ok": True, "providers": repository.get_providers()})

    @app.post("/api/providers/<provider_id>/toggle")
    def api_toggle_provider(provider_id: str):
        body = request.get_json(silent=True) or {}
        if "enabled" not in body:
            return jsonify({"ok": False, "error": "Missing 'enabled' boolean."}), 400
        updated = repository.set_provider_enabled(provider_id, bool(body["enabled"]))
        if not updated:
            return jsonify({"ok": False, "error": "Provider not found."}), 404
        return jsonify({"ok": True, "providers": repository.get_providers()})

    @app.post("/api/providers/health")
    def api_provider_health():
        health = controller.check_provider_health()
        return jsonify({"ok": True, "health": health, "providers": repository.get_providers()})

    @app.post("/api/cache/purge")
    def api_purge_cache():
        removed = repository.purge_expired()
        return jsonify({"ok": True, "removed_entries": removed})

    return app


if __name__ == "__main__":
    cfg = Config()
    application = create_app(cfg)
    application.run(host="127.0.0.1", port=5000, debug=cfg.DEBUG)
